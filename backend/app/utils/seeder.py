import os
import requests
import random
import logging
from sqlalchemy import text
from sqlalchemy.orm import Session
from shapely.geometry import Polygon, LineString, MultiPolygon, box
from shapely.wkt import dumps as wkt_dumps
from shapely.validation import make_valid
import geopandas as gpd
from app.db import engine, SessionLocal
from app.models.models import Parcel, Constraint, SetbackConfig

# Setup logger
logger = logging.getLogger("seeder")
logging.basicConfig(level=logging.INFO)

# Bounding box in Austin, Texas (Residential area with park and water features)
LAT_MIN, LON_MIN = 30.295, -97.715
LAT_MAX, LON_MAX = 30.315, -97.695

def ensure_valid_geom(geom):
    """Clean and validate shapely geometries."""
    if geom is None:
        return None
    if not geom.is_valid:
        try:
            geom = geom.buffer(0)
        except Exception:
            pass
        if not geom.is_valid:
            try:
                geom = make_valid(geom)
            except Exception:
                return None
    return geom

def generate_parcels_grid(rows=8, cols=6) -> list:
    """Procedurally generate parcel geometries in a grid with road buffers and jitter."""
    parcels = []
    
    # Calculate cell dimensions
    d_lat = (LAT_MAX - LAT_MIN) / rows
    d_lon = (LAT_MAX - LAT_MIN) / cols  # scale longitude roughly by latitude span for grid proportions
    d_lon_actual = (LON_MAX - LON_MIN) / cols
    
    # Road buffer (proportion of cell size to leave empty space for roads/easements)
    road_ratio = 0.12
    
    random.seed(42) # Deterministic generation

    for r in range(rows):
        for c in range(cols):
            # Base cell bounds
            cell_lat_min = LAT_MIN + r * d_lat
            cell_lat_max = cell_lat_min + d_lat
            cell_lon_min = LON_MIN + c * d_lon_actual
            cell_lon_max = cell_lon_min + d_lon_actual
            
            # Apply road buffer (shrink cell slightly)
            lat_pad = d_lat * road_ratio
            lon_pad = d_lon_actual * road_ratio
            
            p_lat_min = cell_lat_min + lat_pad
            p_lat_max = cell_lat_max - lat_pad
            p_lon_min = cell_lon_min + lon_pad
            p_lon_max = cell_lon_max - lon_pad
            
            # Jitter corners slightly to make it look "real" and non-perfect
            jitter_scale = 0.08
            j_lat = lat_pad * jitter_scale
            j_lon = lon_pad * jitter_scale
            
            coords = [
                (p_lon_min + random.uniform(-j_lon, j_lon), p_lat_min + random.uniform(-j_lat, j_lat)),
                (p_lon_max + random.uniform(-j_lon, j_lon), p_lat_min + random.uniform(-j_lat, j_lat)),
                (p_lon_max + random.uniform(-j_lon, j_lon), p_lat_max + random.uniform(-j_lat, j_lat)),
                (p_lon_min + random.uniform(-j_lon, j_lon), p_lat_max + random.uniform(-j_lat, j_lat)),
            ]
            
            poly = Polygon(coords)
            poly = ensure_valid_geom(poly)
            if poly:
                parcels.append(poly)
                
    return parcels

def fetch_osm_geometries() -> list:
    """Fetch real building, park, power line, and waterway features from OSM Overpass API."""
    bbox = f"{LAT_MIN},{LON_MIN},{LAT_MAX},{LON_MAX}"
    overpass_url = "https://overpass-api.de/api/interpreter"
    
    # Query for buildings, transmission lines, parks, waterways, wetlands
    query = f"""
    [out:json][timeout:25];
    (
      way["building"]({bbox});
      way["power"="line"]({bbox});
      way["natural"="wetland"]({bbox});
      way["natural"="water"]({bbox});
      way["waterway"]({bbox});
      way["leisure"="park"]({bbox});
      way["boundary"="protected_area"]({bbox});
    );
    out body;
    >;
    out skel qt;
    """
    
    logger.info("Attempting to fetch real GIS data from OpenStreetMap via Overpass API...")
    try:
        response = requests.post(overpass_url, data={"data": query}, timeout=15)
        response.raise_for_status()
        data = response.json()
        
        # Parse nodes and elements
        nodes = {}
        features = []
        
        for elem in data.get("elements", []):
            if elem.get("type") == "node":
                nodes[elem["id"]] = (elem["lon"], elem["lat"])
                
        for elem in data.get("elements", []):
            if elem.get("type") == "way":
                node_ids = elem.get("nodes", [])
                coords = [nodes[nid] for nid in node_ids if nid in nodes]
                if len(coords) < 2:
                    continue
                
                tags = elem.get("tags", {})
                is_closed = node_ids[0] == node_ids[-1]
                
                # Create geom
                if is_closed and len(coords) >= 4:
                    geom = Polygon(coords)
                else:
                    geom = LineString(coords)
                    
                geom = ensure_valid_geom(geom)
                if geom:
                    features.append((geom, tags))
                    
        logger.info(f"Successfully fetched {len(features)} real features from OpenStreetMap.")
        return features
    except Exception as e:
        logger.warning(f"OSM Overpass API fetch failed: {e}. Falling back to procedural seeder.")
        return []

def generate_procedural_constraints(parcels: list) -> list:
    """Generate realistic fake constraints in case OSM fetch fails."""
    features = []
    
    # 1. Add a diagonal wetland/stream crossing the grid
    stream_coords = [(LON_MIN, LAT_MIN + 0.005), (LON_MIN + 0.01, LAT_MIN + 0.01), (LON_MAX, LAT_MAX - 0.005)]
    stream = LineString(stream_coords)
    # Wetlands are buffered stream
    wetlands_geom = stream.buffer(0.0015)
    features.append((wetlands_geom, {"natural": "wetland", "name": "Barton Creek Wetland"}))
    
    # Flood zone is a wider buffer around the stream
    flood_geom = stream.buffer(0.003)
    features.append((flood_geom, {"waterway": "river", "name": "100-Year Flood Zone"}))
    
    # 2. Add transmission line easement
    transmission_coords = [(LON_MIN + 0.005, LAT_MIN), (LON_MAX - 0.005, LAT_MAX)]
    transmission = LineString(transmission_coords)
    features.append((transmission, {"power": "line", "name": "Oncor Transmission Line"}))
    
    # 3. Add buildings inside parcels
    for i, p in enumerate(parcels):
        if i % 3 == 0:  # put buildings on some parcels
            # Center of parcel
            centroid = p.centroid
            # Simple square building
            b_size = 0.0003
            b_poly = box(centroid.x - b_size, centroid.y - b_size, centroid.x + b_size, centroid.y + b_size)
            features.append((b_poly, {"building": "yes", "name": f"Residence {i}"}))
            
    # 4. Add a protected park area
    park_poly = box(LON_MIN + 0.002, LAT_MAX - 0.005, LON_MIN + 0.008, LAT_MAX - 0.001)
    features.append((park_poly, {"leisure": "park", "name": "Zilker Conservation Area"}))
    
    return features

def seed_database(db: Session):
    """Seed the database with parcels and constraint layers."""
    logger.info("Initializing database seeding...")
    
    # 1. Check if parcels already exist
    if db.query(Parcel).count() > 0:
        logger.info("Database already seeded. Skipping seeder.")
        return
        
    # Clear tables to ensure fresh seed
    from app.db import IS_SQLITE
    if IS_SQLITE:
        db.execute(text("DELETE FROM manual_edits;"))
        db.execute(text("DELETE FROM constraints;"))
        db.execute(text("DELETE FROM parcels;"))
    else:
        db.execute(text("TRUNCATE TABLE manual_edits CASCADE;"))
        db.execute(text("TRUNCATE TABLE constraints CASCADE;"))
        db.execute(text("TRUNCATE TABLE parcels CASCADE;"))
    db.commit()

    # 2. Generate Parcels
    parcel_geoms = generate_parcels_grid(rows=6, cols=6)
    
    # 3. Get Constraints (try OSM first, fall back to procedural)
    osm_features = fetch_osm_geometries()
    
    constraints_to_insert = []
    if osm_features:
        for geom, tags in osm_features:
            c_type = None
            name = tags.get("name", "")
            
            if "building" in tags:
                c_type = "buildings"
                if not name: name = "Building Footprint"
            elif "power" in tags and tags["power"] == "line":
                c_type = "transmission_lines"
                if not name: name = "Transmission Line Easement"
            elif "natural" in tags and tags["natural"] in ["water", "wetland"]:
                c_type = "wetlands"
                if not name: name = "Wetland Area"
            elif "waterway" in tags:
                c_type = "flood_zones"
                if not name: name = "FEMA 100-Year Flood Zone"
                # If a line string waterway, buffer it slightly to make a polygon flood zone
                if isinstance(geom, LineString):
                    geom = geom.buffer(0.0008) # approx 80 meters width
            elif "leisure" in tags and tags["leisure"] in ["park", "nature_reserve"]:
                c_type = "protected_areas"
                if not name: name = "Protected Nature Area"
                
            if c_type and geom:
                geom = ensure_valid_geom(geom)
                if geom:
                    constraints_to_insert.append((name, c_type, geom))
    
    # If no OSM features (failed or offline), generate procedurally
    if not constraints_to_insert:
        logger.info("Generating procedural constraints for seeder...")
        proc_features = generate_procedural_constraints(parcel_geoms)
        for geom, tags in proc_features:
            c_type = None
            name = tags.get("name", "")
            if "building" in tags:
                c_type = "buildings"
            elif "power" in tags:
                c_type = "transmission_lines"
            elif "natural" in tags:
                c_type = "wetlands"
            elif "waterway" in tags:
                c_type = "flood_zones"
            elif "leisure" in tags:
                c_type = "protected_areas"
                
            if c_type and geom:
                geom = ensure_valid_geom(geom)
                if geom:
                    constraints_to_insert.append((name, c_type, geom))

    # 4. Insert Parcels
    for i, p_geom in enumerate(parcel_geoms):
        # Calculate approximate acreage in Web Mercator EPSG:3857 for the record
        # Let's project to 3857 to calculate area
        p_gdf = gpd.GeoDataFrame(geometry=[p_geom], crs="EPSG:4326").to_crs(epsg=3857)
        area_acres = p_gdf.geometry.iloc[0].area / 4046.8564224
        
        # Save as WKT string directly for SQLite, ST_GeomFromText for Postgres
        wkt = wkt_dumps(p_geom)
        if IS_SQLITE:
            db.execute(
                text("INSERT INTO parcels (name, geom, total_area_acres) VALUES (:name, :wkt, :area)"),
                {"name": f"Subdivision Lot {i+1}", "wkt": wkt, "area": round(area_acres, 2)}
            )
        else:
            db.execute(
                text("INSERT INTO parcels (name, geom, total_area_acres) VALUES (:name, ST_GeomFromText(:wkt, 4326), :area)"),
                {"name": f"Subdivision Lot {i+1}", "wkt": wkt, "area": round(area_acres, 2)}
            )

    # 5. Insert Constraints
    for name, c_type, geom in constraints_to_insert:
        # Standardize constraints: must be Polygons or MultiPolygons for differences to work nicely
        if isinstance(geom, LineString):
            # Buffer lines slightly if they aren't buffered (e.g. transmission lines buffer by 0.0001 degrees)
            geom = geom.buffer(0.0001)
            
        geom = ensure_valid_geom(geom)
        if geom and not geom.is_empty:
            wkt = wkt_dumps(geom)
            if IS_SQLITE:
                db.execute(
                    text("INSERT INTO constraints (name, type, geom) VALUES (:name, :type, :wkt)"),
                    {"name": name, "type": c_type, "wkt": wkt}
                )
            else:
                db.execute(
                    text("INSERT INTO constraints (name, type, geom) VALUES (:name, :type, ST_GeomFromText(:wkt, 4326))"),
                    {"name": name, "type": c_type, "wkt": wkt}
                )
            
    db.commit()
    logger.info("Successfully seeded database tables with parcels and constraints!")

if __name__ == "__main__":
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
