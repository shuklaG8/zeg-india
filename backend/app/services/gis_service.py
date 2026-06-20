import logging
import geopandas as gpd
from shapely.geometry import shape, mapping
from shapely.ops import unary_union
from shapely.validation import make_valid
import json
from typing import Dict, Any, List
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.models.models import Parcel, Constraint, ManualEdit, SetbackConfig

logger = logging.getLogger("gis_service")
logging.basicConfig(level=logging.INFO)

# Conversion factor: 1 acre = 4046.8564224 square meters
SQ_METERS_TO_ACRES = 4046.8564224

def ensure_valid(geom):
    """Ensure a geometry is valid. If invalid, fix it using buffer(0) or make_valid."""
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
            except Exception as e:
                logger.error(f"Failed to validate geometry: {e}")
    return geom

def run_buildable_analysis(
    db: Session,
    parcel_id: int,
    setbacks: Dict[str, float]
) -> Dict[str, Any]:
    """
    Performs the buildable land analysis for a given parcel and setback settings.
    - Projects boundaries to EPSG:3857 (Web Mercator).
    - Fetches constraints intersecting the parcel boundary.
    - Buffers constraints based on setback values (converted from feet to meters).
    - Computes initial buildable space.
    - Applies manual exclusions and restorations.
    - Calculates acreage statistics.
    - Returns geojsons in EPSG:4326.
    """
    # 1. Fetch parcel
    parcel_record = db.query(Parcel).filter(Parcel.id == parcel_id).first()
    if not parcel_record:
        raise ValueError(f"Parcel with ID {parcel_id} not found.")

    # Convert parcel geom (stored as Hex WKB or WKT) to Shapely geometry
    from app.db import IS_SQLITE
    from shapely.wkt import loads as wkt_loads

    if IS_SQLITE:
        parcel_wkt = db.execute(
            text("SELECT geom FROM parcels WHERE id = :id"),
            {"id": parcel_id}
        ).scalar()
    else:
        parcel_wkt = db.execute(
            text("SELECT ST_AsText(geom) FROM parcels WHERE id = :id"),
            {"id": parcel_id}
        ).scalar()
    
    if not parcel_wkt:
        raise ValueError(f"Could not retrieve spatial geometry for parcel ID {parcel_id}.")

    # Load into GeoPandas GeoDataFrame (EPSG:4326)
    parcel_geom = wkt_loads(parcel_wkt)
    parcel_geom = ensure_valid(parcel_geom)
    
    parcel_gdf = gpd.GeoDataFrame(geometry=[parcel_geom], crs="EPSG:4326")
    parcel_gdf_projected = parcel_gdf.to_crs(epsg=3857)
    parcel_geom_proj = parcel_gdf_projected.geometry.iloc[0]
    total_area_sqm = parcel_geom_proj.area
    total_area_acres = total_area_sqm / SQ_METERS_TO_ACRES

    # 2. Fetch intersecting constraints (using spatial index in PostGIS or Python filtering in SQLite)
    if IS_SQLITE:
        # Fetch all constraints and filter them in Python using Shapely for SQLite compatibility
        all_constraints = db.execute(text("SELECT id, name, type, geom as geom_wkt FROM constraints")).fetchall()
        constraints_records = []
        for c in all_constraints:
            try:
                c_geom = wkt_loads(c.geom_wkt)
                if c_geom.intersects(parcel_geom):
                    constraints_records.append(c)
            except Exception as ex:
                logger.error(f"Error checking intersection for constraint {c.id}: {ex}")
    else:
        constraints_query = """
            SELECT c.id, c.name, c.type, ST_AsText(c.geom) as geom_wkt
            FROM constraints c, parcels p
            WHERE p.id = :parcel_id AND ST_Intersects(c.geom, p.geom)
        """
        constraints_records = db.execute(text(constraints_query), {"parcel_id": parcel_id}).fetchall()

    # Group constraints by type
    constraints_by_type: Dict[str, List[Any]] = {
        "wetlands": [],
        "flood_zones": [],
        "transmission_lines": [],
        "buildings": [],
        "protected_areas": []
    }
    for record in constraints_records:
        if record.type in constraints_by_type:
            constraints_by_type[record.type].append(wkt_loads(record.geom_wkt))

    # Apply buffers (setbacks are in feet, convert to meters: 1 ft = 0.3048 m)
    buffered_constraints_proj_by_type = {}
    breakdown_acres = {}

    for c_type, geoms in constraints_by_type.items():
        buffer_ft = setbacks.get(f"{c_type.rstrip('_s')}_buffer", 0.0)
        # Handle naming difference if prompt used transmission_buffer instead of transmission_lines_buffer
        if c_type == "transmission_lines" and "transmission_buffer" in setbacks:
            buffer_ft = setbacks["transmission_buffer"]
        elif c_type == "flood_zones" and "flood_buffer" in setbacks:
            buffer_ft = setbacks["flood_buffer"]
        elif c_type == "wetlands" and "wetland_buffer" in setbacks:
            buffer_ft = setbacks["wetland_buffer"]
        elif c_type == "buildings" and "building_buffer" in setbacks:
            buffer_ft = setbacks["building_buffer"]
        elif c_type == "protected_areas" and "protected_buffer" in setbacks:
            buffer_ft = setbacks["protected_buffer"]

        buffer_m = buffer_ft * 0.3048

        if not geoms:
            buffered_constraints_proj_by_type[c_type] = None
            breakdown_acres[c_type] = 0.0
            continue

        # Load into GDF and project
        c_gdf = gpd.GeoDataFrame(geometry=geoms, crs="EPSG:4326").to_crs(epsg=3857)
        # Apply buffer to each constraint geometry
        c_gdf.geometry = c_gdf.geometry.map(lambda g: ensure_valid(g).buffer(buffer_m) if buffer_m > 0 else ensure_valid(g))
        
        # Take union of this constraint type
        union_geom = unary_union(c_gdf.geometry.tolist())
        union_geom = ensure_valid(union_geom)
        buffered_constraints_proj_by_type[c_type] = union_geom

        # Calculate breakdown: overlap of this constraint buffer with the parcel
        overlap = union_geom.intersection(parcel_geom_proj)
        overlap = ensure_valid(overlap)
        breakdown_acres[c_type] = overlap.area / SQ_METERS_TO_ACRES if not overlap.is_empty else 0.0

    # 3. Calculate overall constraints union
    all_buffered_geoms = [geom for geom in buffered_constraints_proj_by_type.values() if geom is not None and not geom.is_empty]
    if all_buffered_geoms:
        total_constraints_union = unary_union(all_buffered_geoms)
        total_constraints_union = ensure_valid(total_constraints_union)
    else:
        total_constraints_union = None

    # 4. Fetch manual edits for parcel
    if IS_SQLITE:
        edits_records = db.execute(
            text("SELECT edit_type, geom as geom_wkt FROM manual_edits WHERE parcel_id = :parcel_id"),
            {"parcel_id": parcel_id}
        ).fetchall()
    else:
        edits_records = db.execute(
            text("SELECT edit_type, ST_AsText(geom) as geom_wkt FROM manual_edits WHERE parcel_id = :parcel_id"),
            {"parcel_id": parcel_id}
        ).fetchall()

    exclusions_geoms = []
    restorations_geoms = []
    for r in edits_records:
        g = wkt_loads(r.geom_wkt)
        g = ensure_valid(g)
        if r.edit_type == "exclude":
            exclusions_geoms.append(g)
        elif r.edit_type == "restore":
            restorations_geoms.append(g)

    # Project manual edits
    exclusions_union = None
    if exclusions_geoms:
        ex_gdf = gpd.GeoDataFrame(geometry=exclusions_geoms, crs="EPSG:4326").to_crs(epsg=3857)
        exclusions_union = unary_union(ex_gdf.geometry.tolist())
        exclusions_union = ensure_valid(exclusions_union)

    restorations_union = None
    if restorations_geoms:
        res_gdf = gpd.GeoDataFrame(geometry=restorations_geoms, crs="EPSG:4326").to_crs(epsg=3857)
        restorations_union = unary_union(res_gdf.geometry.tolist())
        restorations_union = ensure_valid(restorations_union)

    # 5. Calculate buildable and excluded area
    # Buildable = Parcel - Constraints - ManualExclusions + ManualRestorations
    
    # Base buildable space (Parcel minus Constraints)
    if total_constraints_union and not total_constraints_union.is_empty:
        buildable_geom = parcel_geom_proj.difference(total_constraints_union)
    else:
        buildable_geom = parcel_geom_proj
    
    buildable_geom = ensure_valid(buildable_geom)

    # Apply manual exclusions
    if exclusions_union and not exclusions_union.is_empty:
        buildable_geom = buildable_geom.difference(exclusions_union)
        buildable_geom = ensure_valid(buildable_geom)

    # Apply manual restorations (must intersect with original parcel)
    if restorations_union and not restorations_union.is_empty:
        restorations_in_parcel = restorations_union.intersection(parcel_geom_proj)
        restorations_in_parcel = ensure_valid(restorations_in_parcel)
        buildable_geom = buildable_geom.union(restorations_in_parcel)
        buildable_geom = ensure_valid(buildable_geom)

    # Calculate actual buildable and excluded acres
    buildable_area_acres = buildable_geom.area / SQ_METERS_TO_ACRES if not buildable_geom.is_empty else 0.0
    
    # Excluded geometry is whatever is inside the parcel but NOT buildable
    excluded_geom = parcel_geom_proj.difference(buildable_geom)
    excluded_geom = ensure_valid(excluded_geom)
    excluded_area_acres = excluded_geom.area / SQ_METERS_TO_ACRES if not excluded_geom.is_empty else 0.0

    # Project buildable and excluded geometries back to EPSG:4326 for GeoJSON representation
    buildable_geojson = {"type": "FeatureCollection", "features": []}
    if not buildable_geom.is_empty:
        b_gdf = gpd.GeoDataFrame(geometry=[buildable_geom], crs="EPSG:3857").to_crs(epsg=4326)
        buildable_geojson = mapping(b_gdf.geometry.iloc[0])

    excluded_geojson = {"type": "FeatureCollection", "features": []}
    if not excluded_geom.is_empty:
        ex_gdf = gpd.GeoDataFrame(geometry=[excluded_geom], crs="EPSG:3857").to_crs(epsg=4326)
        excluded_geojson = mapping(ex_gdf.geometry.iloc[0])

    # Construct the final result structure
    return {
        "total_area_acres": round(total_area_acres, 2),
        "excluded_area_acres": round(excluded_area_acres, 2),
        "buildable_area_acres": round(buildable_area_acres, 2),
        "breakdown": {
            "wetlands": round(breakdown_acres["wetlands"], 2),
            "flood_zones": round(breakdown_acres["flood_zones"], 2),
            "transmission_lines": round(breakdown_acres["transmission_lines"], 2),
            "buildings": round(breakdown_acres["buildings"], 2),
            "protected_areas": round(breakdown_acres["protected_areas"], 2),
        },
        "buildable_geojson": buildable_geojson,
        "excluded_geojson": excluded_geojson
    }
