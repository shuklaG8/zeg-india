import pytest
import geopandas as gpd
from shapely.geometry import Polygon, box, LineString
from shapely.ops import unary_union
from app.services.gis_service import ensure_valid, SQ_METERS_TO_ACRES

def test_ensure_valid_valid_geometry():
    """Verify that ensure_valid keeps valid geometries intact."""
    p = Polygon([(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)])
    assert p.is_valid
    res = ensure_valid(p)
    assert res.equals(p)

def test_ensure_valid_invalid_geometry():
    """Verify that ensure_valid repairs invalid geometries (self-intersection bowties)."""
    # Bowtie polygon (invalid due to self-intersection at (1, 1))
    bowtie = Polygon([(0, 0), (2, 2), (2, 0), (0, 2), (0, 0)])
    assert not bowtie.is_valid
    
    repaired = ensure_valid(bowtie)
    assert repaired is not None
    assert repaired.is_valid

def test_area_calculations_and_projections():
    """Verify that coordinates project correctly and convert to acreage."""
    # Let's create a parcel in EPSG:4326 (WGS84) in Austin, Texas
    # Let's say a square parcel roughly 100 meters on each side
    # Approx 0.001 degrees is ~111 meters at equator
    lon_min, lat_min = -97.710, 30.300
    lon_max, lat_max = -97.709, 30.301
    
    parcel_wgs84 = box(lon_min, lat_min, lon_max, lat_max)
    
    # Project to EPSG:3857 using GeoPandas
    gdf = gpd.GeoDataFrame(geometry=[parcel_wgs84], crs="EPSG:4326").to_crs(epsg=3857)
    projected_geom = gdf.geometry.iloc[0]
    
    # Square size in meters (Mercator projected)
    area_sqm = projected_geom.area
    area_acres = area_sqm / SQ_METERS_TO_ACRES
    
    assert area_sqm > 0
    # In Web Mercator (EPSG:3857) at 30N, area is exaggerated by ~33%. 
    # The true area is ~2.4 acres, but Mercator yields ~3.5 acres.
    assert 3.0 < area_acres < 4.0

def test_gis_difference_operations():
    """Verify that constraints difference correctly subtracts from a parcel polygon."""
    # Generate simple shapes in EPSG:3857 space (meters)
    parcel = box(0, 0, 100, 100) # 10,000 sqm
    
    # Constraint (Wetland) intersecting right half of parcel
    wetland = box(50, 0, 150, 100) # overlaps 5,000 sqm of parcel
    
    # Setback buffer of 10 meters on wetland
    wetland_buffered = wetland.buffer(10)
    
    # Excluded area is intersection of buffered wetland with parcel
    excluded = wetland_buffered.intersection(parcel)
    
    # Buildable is parcel minus buffered wetland
    buildable = parcel.difference(wetland_buffered)
    
    # Check areas
    assert buildable.area < 5000.0  # smaller than 50% because of buffer
    assert excluded.area > 5000.0   # larger than 50% because of buffer
    assert buildable.area + excluded.area == pytest.approx(parcel.area)

def test_manual_edits_overlay():
    """Verify that manual exclusions and restorations apply override rules correctly."""
    # Base parcel (100x100 = 10,000 sqm)
    parcel = box(0, 0, 100, 100)
    
    # Initial buildable (e.g. whole parcel)
    buildable = parcel
    
    # 1. Apply manual exclusion polygon of 20x20 in center
    exclusion = box(40, 40, 60, 60) # 400 sqm
    buildable_after_ex = buildable.difference(exclusion)
    assert buildable_after_ex.area == 9600.0
    
    # 2. Apply manual restoration polygon (overlaps exclusion but adds back)
    # Restore a 10x10 area inside the excluded center
    restoration = box(45, 45, 55, 55) # 100 sqm
    
    # Restorations must be intersected with parcel boundary
    restoration_in_parcel = restoration.intersection(parcel)
    
    # Union it back to buildable
    final_buildable = buildable_after_ex.union(restoration_in_parcel)
    
    # Final buildable area should be 9600 + 100 = 9700 sqm
    assert final_buildable.area == 9700.0
