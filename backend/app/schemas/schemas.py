from pydantic import BaseModel, Field
from typing import Dict, Any, Optional

class SetbackConfigSchema(BaseModel):
    key: str
    value: float
    description: Optional[str] = None

    class Config:
        from_attributes = True

class SetbacksInput(BaseModel):
    wetland_buffer: float = Field(..., description="Setback for wetlands in feet")
    transmission_buffer: float = Field(..., description="Setback for transmission lines in feet")
    building_buffer: float = Field(..., description="Setback for buildings in feet")
    flood_buffer: float = Field(..., description="Setback for flood zones in feet")
    protected_buffer: float = Field(..., description="Setback for protected areas in feet")

class AnalyzeRequest(BaseModel):
    parcel_id: int
    setbacks: Optional[SetbacksInput] = None

class ExcludeAreaRequest(BaseModel):
    parcel_id: int
    geojson: Dict[str, Any] = Field(..., description="GeoJSON Feature or Geometry representing the drawn area to exclude")

class RestoreAreaRequest(BaseModel):
    parcel_id: int
    geojson: Dict[str, Any] = Field(..., description="GeoJSON Feature or Geometry representing the drawn area to restore")

class AnalysisBreakdown(BaseModel):
    wetlands: float = 0.0
    flood_zones: float = 0.0
    transmission_lines: float = 0.0
    buildings: float = 0.0
    protected_areas: float = 0.0

class AnalyzeResponse(BaseModel):
    total_area_acres: float
    excluded_area_acres: float
    buildable_area_acres: float
    breakdown: AnalysisBreakdown
    buildable_geojson: Dict[str, Any]
    excluded_geojson: Dict[str, Any]

class ParcelResponse(BaseModel):
    id: int
    name: str
    total_area_acres: float
    geojson: Dict[str, Any]

class HealthResponse(BaseModel):
    status: str
    database: str
