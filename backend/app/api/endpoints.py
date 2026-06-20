from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import text
from shapely.geometry import shape, mapping
from shapely.wkt import loads as wkt_loads
import json
from typing import Dict, Any, Optional
from app.db import IS_SQLITE

from app.db import get_db
from app.models.models import Parcel, Constraint, ManualEdit, SetbackConfig
from app.schemas.schemas import (
    AnalyzeRequest, AnalyzeResponse, ExcludeAreaRequest, RestoreAreaRequest,
    SetbacksInput, SetbackConfigSchema, ParcelResponse, HealthResponse
)
from app.services.gis_service import run_buildable_analysis

router = APIRouter()

@router.get("/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)):
    """Check backend application and database connectivity status."""
    try:
        # Simple database ping
        db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except Exception as e:
        return {"status": "error", "database": f"disconnected: {str(e)}"}

@router.get("/setbacks")
def get_setbacks(db: Session = Depends(get_db)):
    """Retrieve the current default setbacks configurations from the database."""
    configs = db.query(SetbackConfig).all()
    # Map to dictionary
    result = {}
    for c in configs:
        result[c.key] = c.value
    
    # Ensure all keys exist, fallback if needed
    defaults = {
        "wetland_buffer": 50.0,
        "transmission_buffer": 100.0,
        "building_buffer": 25.0,
        "flood_buffer": 0.0,
        "protected_buffer": 0.0
    }
    for k, v in defaults.items():
        if k not in result:
            result[k] = v
            
    return result

@router.put("/setbacks")
def update_setbacks(setbacks: SetbacksInput, db: Session = Depends(get_db)):
    """Update system-wide setback buffers in the database."""
    for key, val in setbacks.model_dump().items():
        config_record = db.query(SetbackConfig).filter(SetbackConfig.key == key).first()
        if config_record:
            config_record.value = val
        else:
            new_config = SetbackConfig(key=key, value=val, description=f"Buffer distance for {key}")
            db.add(new_config)
    db.commit()
    return get_setbacks(db)

@router.get("/parcel/list")
def list_parcels(db: Session = Depends(get_db)):
    """Retrieve a list of all parcels (metadata only, no heavy geometries) for list selection."""
    query = "SELECT id, name, total_area_acres FROM parcels ORDER BY id"
    records = db.execute(text(query)).fetchall()
    return [{"id": r.id, "name": r.name, "total_area_acres": r.total_area_acres} for r in records]

@router.get("/parcel/all-geojson")
def get_all_parcels_geojson(db: Session = Depends(get_db)):
    """Retrieve all parcels as a single GeoJSON FeatureCollection for map background rendering and selection."""
    if IS_SQLITE:
        query = "SELECT id, name, total_area_acres, geom FROM parcels"
        records = db.execute(text(query)).fetchall()
        features = []
        for r in records:
            features.append({
                "type": "Feature",
                "id": r.id,
                "geometry": mapping(wkt_loads(r.geom)) if r.geom else {},
                "properties": {
                    "id": r.id,
                    "name": r.name,
                    "total_area_acres": r.total_area_acres
                }
            })
    else:
        query = "SELECT id, name, total_area_acres, ST_AsGeoJSON(geom) as geom_json FROM parcels"
        records = db.execute(text(query)).fetchall()
        features = []
        for r in records:
            features.append({
                "type": "Feature",
                "id": r.id,
                "geometry": json.loads(r.geom_json) if r.geom_json else {},
                "properties": {
                    "id": r.id,
                    "name": r.name,
                    "total_area_acres": r.total_area_acres
                }
            })
    return {
        "type": "FeatureCollection",
        "features": features
    }

@router.get("/parcel/{id}", response_model=ParcelResponse)
def get_parcel(id: int, db: Session = Depends(get_db)):
    """Retrieve a parcel by ID, including its boundary geometry as GeoJSON."""
    parcel = db.query(Parcel).filter(Parcel.id == id).first()
    if not parcel:
        raise HTTPException(status_code=404, detail=f"Parcel with ID {id} not found")
        
    if IS_SQLITE:
        wkt = db.execute(
            text("SELECT geom FROM parcels WHERE id = :id"),
            {"id": id}
        ).scalar()
        geom_geojson = json.dumps(mapping(wkt_loads(wkt))) if wkt else "{}"
    else:
        geom_geojson = db.execute(
            text("SELECT ST_AsGeoJSON(geom) FROM parcels WHERE id = :id"),
            {"id": id}
        ).scalar()
    
    return {
        "id": parcel.id,
        "name": parcel.name,
        "total_area_acres": parcel.total_area_acres or 0.0,
        "geojson": json.loads(geom_geojson) if geom_geojson else {}
    }

@router.get("/constraints")
def get_constraints(parcel_id: Optional[int] = None, db: Session = Depends(get_db)):
    """
    Retrieve constraints as a GeoJSON FeatureCollection.
    If parcel_id is provided, returns only constraints intersecting the parcel boundary.
    """
    if IS_SQLITE:
        if parcel_id:
            parcel_wkt = db.execute(text("SELECT geom FROM parcels WHERE id = :id"), {"id": parcel_id}).scalar()
            if not parcel_wkt:
                raise HTTPException(status_code=404, detail="Parcel geometry not found")
            parcel_geom = wkt_loads(parcel_wkt)
            
            all_records = db.execute(text("SELECT id, name, type, geom FROM constraints")).fetchall()
            features = []
            for r in all_records:
                try:
                    c_geom = wkt_loads(r.geom)
                    if c_geom.intersects(parcel_geom):
                        features.append({
                            "type": "Feature",
                            "id": r.id,
                            "geometry": mapping(c_geom),
                            "properties": {
                                "name": r.name,
                                "type": r.type
                            }
                        })
                except Exception:
                    continue
            return {"type": "FeatureCollection", "features": features}
        else:
            records = db.execute(text("SELECT id, name, type, geom FROM constraints")).fetchall()
            features = []
            for r in records:
                try:
                    features.append({
                        "type": "Feature",
                        "id": r.id,
                        "geometry": mapping(wkt_loads(r.geom)),
                        "properties": {
                            "name": r.name,
                            "type": r.type
                        }
                    })
                except Exception:
                    continue
            return {"type": "FeatureCollection", "features": features}

    if parcel_id:
        query = """
            SELECT c.id, c.name, c.type, ST_AsGeoJSON(c.geom) as geom_json
            FROM constraints c, parcels p
            WHERE p.id = :parcel_id AND ST_Intersects(c.geom, p.geom)
        """
        records = db.execute(text(query), {"parcel_id": parcel_id}).fetchall()
    else:
        query = "SELECT id, name, type, ST_AsGeoJSON(geom) as geom_json FROM constraints"
        records = db.execute(text(query)).fetchall()

    features = []
    for r in records:
        features.append({
            "type": "Feature",
            "id": r.id,
            "geometry": json.loads(r.geom_json),
            "properties": {
                "name": r.name,
                "type": r.type
            }
        })
        
    return {
        "type": "FeatureCollection",
        "features": features
    }

@router.post("/analyze", response_model=AnalyzeResponse)
def analyze_parcel(request: AnalyzeRequest, db: Session = Depends(get_db)):
    """
    Run buildable area analysis for a parcel.
    If setbacks are not provided in the payload, defaults to database setbacks configuration.
    """
    try:
        # Load setback values
        if request.setbacks:
            setback_dict = request.setbacks.model_dump()
        else:
            setback_dict = get_setbacks(db)
            
        result = run_buildable_analysis(db, request.parcel_id, setback_dict)
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")

@router.post("/exclude-area", response_model=AnalyzeResponse)
def exclude_area(request: ExcludeAreaRequest, db: Session = Depends(get_db)):
    """
    Subtract drawn geometry from the buildable area of the parcel.
    Stores the exclusion polygon, re-runs analysis, and returns updated metrics.
    """
    try:
        # Extract geometry from input GeoJSON
        geojson = request.geojson
        if "geometry" in geojson:
            geom_dict = geojson["geometry"]
        else:
            geom_dict = geojson
            
        # Save to manual_edits
        shapely_geom = shape(geom_dict)
        from shapely.wkt import dumps as wkt_dumps
        wkt = wkt_dumps(shapely_geom)
        
        if IS_SQLITE:
            db.execute(
                text("INSERT INTO manual_edits (parcel_id, edit_type, geom) VALUES (:pid, 'exclude', :wkt)"),
                {"pid": request.parcel_id, "wkt": wkt}
            )
        else:
            db.execute(
                text("INSERT INTO manual_edits (parcel_id, edit_type, geom) VALUES (:pid, 'exclude', ST_GeomFromText(:wkt, 4326))"),
                {"pid": request.parcel_id, "wkt": wkt}
            )
        db.commit()
        
        # Re-run analysis and return results
        setback_dict = get_setbacks(db)
        return run_buildable_analysis(db, request.parcel_id, setback_dict)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Failed to record exclusion: {str(e)}")

@router.post("/restore-area", response_model=AnalyzeResponse)
def restore_area(request: RestoreAreaRequest, db: Session = Depends(get_db)):
    """
    Add drawn geometry back into the buildable area of the parcel.
    Stores the restoration polygon, re-runs analysis, and returns updated metrics.
    """
    try:
        geojson = request.geojson
        if "geometry" in geojson:
            geom_dict = geojson["geometry"]
        else:
            geom_dict = geojson
            
        # Save to manual_edits
        shapely_geom = shape(geom_dict)
        from shapely.wkt import dumps as wkt_dumps
        wkt = wkt_dumps(shapely_geom)
        
        if IS_SQLITE:
            db.execute(
                text("INSERT INTO manual_edits (parcel_id, edit_type, geom) VALUES (:pid, 'restore', :wkt)"),
                {"pid": request.parcel_id, "wkt": wkt}
            )
        else:
            db.execute(
                text("INSERT INTO manual_edits (parcel_id, edit_type, geom) VALUES (:pid, 'restore', ST_GeomFromText(:wkt, 4326))"),
                {"pid": request.parcel_id, "wkt": wkt}
            )
        db.commit()
        
        # Re-run analysis and return results
        setback_dict = get_setbacks(db)
        return run_buildable_analysis(db, request.parcel_id, setback_dict)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Failed to record restoration: {str(e)}")

@router.post("/clear-edits", response_model=AnalyzeResponse)
def clear_edits(request: Dict[str, int], db: Session = Depends(get_db)):
    """Clear all manual drawings (exclusions and restorations) for a parcel."""
    parcel_id = request.get("parcel_id")
    if not parcel_id:
        raise HTTPException(status_code=400, detail="parcel_id is required")
    try:
        db.execute(
            text("DELETE FROM manual_edits WHERE parcel_id = :pid"),
            {"pid": parcel_id}
        )
        db.commit()
        
        setback_dict = get_setbacks(db)
        return run_buildable_analysis(db, parcel_id, setback_dict)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to clear manual edits: {str(e)}")
