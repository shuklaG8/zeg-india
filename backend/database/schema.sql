-- Enable PostGIS extension
CREATE EXTENSION IF NOT EXISTS postgis;

-- Setback configurations table
CREATE TABLE IF NOT EXISTS setback_config (
    key VARCHAR(50) PRIMARY KEY,
    value DOUBLE PRECISION NOT NULL,
    description VARCHAR(255)
);

-- Seed default setback values (in feet)
INSERT INTO setback_config (key, value, description) VALUES
('wetland_buffer', 50.0, 'Setback buffer for wetlands in feet'),
('transmission_buffer', 100.0, 'Setback buffer for transmission line easements in feet'),
('building_buffer', 25.0, 'Setback buffer for building footprints in feet'),
('flood_buffer', 0.0, 'Setback buffer for flood zones in feet'),
('protected_buffer', 0.0, 'Setback buffer for protected areas in feet')
ON CONFLICT (key) DO NOTHING;

-- Parcels table
CREATE TABLE IF NOT EXISTS parcels (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100),
    geom GEOMETRY(Geometry, 4326) NOT NULL,
    total_area_acres DOUBLE PRECISION
);

-- Spatial index on parcels geometry
CREATE INDEX IF NOT EXISTS idx_parcels_geom ON parcels USING GIST (geom);

-- Constraints table
CREATE TABLE IF NOT EXISTS constraints (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100),
    type VARCHAR(50) NOT NULL, -- 'wetlands', 'flood_zones', 'transmission_lines', 'buildings', 'protected_areas'
    geom GEOMETRY(Geometry, 4326) NOT NULL
);

-- Spatial and standard indexes on constraints
CREATE INDEX IF NOT EXISTS idx_constraints_geom ON constraints USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_constraints_type ON constraints(type);

-- Manual edits table
CREATE TABLE IF NOT EXISTS manual_edits (
    id SERIAL PRIMARY KEY,
    parcel_id INTEGER NOT NULL REFERENCES parcels(id) ON DELETE CASCADE,
    edit_type VARCHAR(20) NOT NULL, -- 'exclude', 'restore'
    geom GEOMETRY(Geometry, 4326) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Spatial and foreign key indexes on manual edits
CREATE INDEX IF NOT EXISTS idx_manual_edits_geom ON manual_edits USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_manual_edits_parcel_id ON manual_edits(parcel_id);
