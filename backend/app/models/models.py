from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, text
from sqlalchemy.sql import func
from app.db import Base

class SetbackConfig(Base):
    __tablename__ = "setback_config"

    key = Column(String(50), primary_key=True)
    value = Column(Float, nullable=False)
    description = Column(String(255))

class Parcel(Base):
    __tablename__ = "parcels"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100))
    # We define geom as a String, but it represents the PostGIS geometry column.
    # To fetch as GeoJSON or WKT, we use ST_AsGeoJSON or ST_AsText.
    geom = Column(String, nullable=False)
    total_area_acres = Column(Float)

class Constraint(Base):
    __tablename__ = "constraints"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100))
    type = Column(String(50), nullable=False, index=True) # 'wetlands', 'flood_zones', 'transmission_lines', 'buildings', 'protected_areas'
    geom = Column(String, nullable=False)

class ManualEdit(Base):
    __tablename__ = "manual_edits"

    id = Column(Integer, primary_key=True, index=True)
    parcel_id = Column(Integer, ForeignKey("parcels.id", ondelete="CASCADE"), nullable=False, index=True)
    edit_type = Column(String(20), nullable=False) # 'exclude', 'restore'
    geom = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
