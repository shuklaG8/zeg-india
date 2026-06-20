# Terralyze GIS - Buildable Land Area Analytics App

A production-grade, full-stack spatial analysis application that calculates and visualizes buildable land area for real property parcels by subtracting environmental and physical constraints (Wetlands, FEMA Flood Zones, Transmission Easements, Building Footprints, and Protected Areas) in real time.

---

## 1. System Architecture

The application is built as a three-tier architecture:
1.  **Frontend SPA (React, TypeScript, Vite)**: Renders the interactive map (MapLibre GL JS), manages vector sources/layers, and embeds drawing utilities (Mapbox Draw) for manual polygon exclusions and restorations.
2.  **API Gateway (FastAPI, Python)**: Serves endpoints, validates inputs via Pydantic, connects to the DB via SQLAlchemy, and executes geometry workflows.
3.  **Spatial Calculation Engine (GeoPandas & Shapely)**: Performs high-performance geometry overlay operations, including projection, buffering, union, intersection, and difference.
4.  **Database (PostgreSQL 15 + PostGIS)**: Handles spatial storage and spatial indexing (`GIST`) for fast query execution.

### Architecture Flow

```mermaid
graph TD
    User[Developer / User] -->|1. Adjust Setbacks / Select Parcel| ReactApp[React Frontend Client]
    ReactApp -->|2. Draw Exclude / Restore Polygon| DrawCtrl[MapLibre GL Draw]
    ReactApp -->|3. POST /api/analyze| API[FastAPI Web Server]
    DrawCtrl -->|4. POST /api/exclude-area| API
    
    subgraph FastAPI Backend
        API -->|5. ORM Sessions| DBClient[SQLAlchemy Client]
        API -->|6. Geometries to compute| GIS[GeoPandas & Shapely Engine]
    end

    subgraph PostGIS Database
        DBClient -->|7. spatial query ST_Intersects| PostGIS[(PostgreSQL + PostGIS)]
    end

    PostGIS -->|8. Filtered GIS Records| DBClient
    DBClient -->|9. Pass WKT data| GIS
    GIS -->|10. Difference / Union (EPSG:3081)| API
    API -->|11. GeoJSON (EPSG:4326) + Stats| ReactApp
    ReactApp -->|12. Render Vector Layers| MapWindow[MapLibre GL Map]
```

---

## 2. GIS Operations & Processing Logic

Geospatial operations in web applications face two challenges: **coordinate accuracy** (WGS84 degrees are unsuited for meter/foot calculations) and **performance overhead** (large geometries can stall processes). We resolve these challenges with the following sequence:

### Coordinate Reference Systems (CRS) Workflow
1.  **Data Interchange (EPSG:4326)**: All geometries are stored in the database and exchanged with the frontend in **WGS84 decimal degrees** for native GeoJSON support in MapLibre.
2.  **Processing Projection (EPSG:3081)**: For all spatial buffering and area math, we project geometries to **Texas Centric Albers Equal Area** (EPSG:3081). This projection uses meters and provides minimal area distortion across the state of Texas.
3.  **Buffer Scaling**: Setback values are inputted in **feet** and dynamically converted to **meters** ($1\text{ ft} = 0.3048\text{ m}$) before calling the Shapely `.buffer(distance)` operation on projected coordinates.

### Sequence of Spatial Operations
For any given parcel and setback configuration:
1.  **Boundary Load**: Fetch parcel boundary and calculate its total area:
    $$\text{Total Acres} = \frac{\text{Projected Area (sq. meters)}}{4046.8564224}$$
2.  **Constraints Querying**: Fetch all constraints intersecting the parcel's bounding box from PostGIS using an indexed spatial filter:
    `ST_Intersects(constraint_geom, parcel_geom)`
3.  **Type-specific Buffering**:
    -   Group constraints by type (wetlands, buildings, etc.).
    -   For each type, project geometries to `EPSG:3081` and buffer them by their configured setback distance.
    -   Take the `unary_union` of the buffered polygons for that type.
    -   Intersect with the parcel to calculate the individual breakdown area in acres for that constraint.
4.  **Dissolve / Union Constraints**:
    -   Combine the buffered geometries of all constraint types.
    -   Take the global `unary_union` of all constraints. Let's call this `ConstraintsUnion`.
5.  **Calculate Initial Buildable space**:
    $$\text{InitialBuildable} = \text{Parcel} \setminus \text{ConstraintsUnion}$$
6.  **Apply Manual Adjustments**:
    -   Fetch user drawings associated with the parcel from the database.
    -   **Exclusions**: Take the `unary_union` of manual exclusions, project them, and subtract from the buildable area:
        $$\text{Buildable} = \text{InitialBuildable} \setminus \text{Exclusions}$$
    -   **Restorations (Overrides)**: Take the `unary_union` of manual restorations, project them, and restrict them to the parcel boundary (to prevent users restoring land outside the property). Union this with the buildable area:
        $$\text{FinalBuildable} = \text{Buildable} \cup (\text{Restorations} \cap \text{Parcel})$$
7.  **Finalize Outputs**:
    -   $$\text{ExcludedArea} = \text{Parcel} \setminus \text{FinalBuildable}$$
    -   Compute final acreages for `FinalBuildable` and `ExcludedArea`.
    -   Project both geometries back to `EPSG:4326` and convert to GeoJSON format.

---

## 3. Configurable Setbacks Reference

Setbacks protect structures and environment according to civil, ecological, and utility codes. Default configuration settings in the app are backed by the following standards:

| Setback Parameter | Default Value | Regulatory Purpose / Justification |
| :--- | :--- | :--- |
| **Wetlands Buffer** | **50 feet** | Protects fragile riparian zones from agricultural/urban runoff. Sourced from EPA wetland buffer recommendations and municipal zoning laws. |
| **Transmission Buffer** | **100 feet** | Safety clearance around high-voltage power lines. Prevents fires, electromagnetic interference, and structure contact. Sourced from typical utility easement widths. |
| **Building Buffer** | **25 feet** | Minimum structural fire spacing and property line offset requirements. Sourced from IBC (International Building Code) and Texas municipal fire zoning. |
| **FEMA Flood Buffer** | **0 feet** | Direct avoidance boundary. While building in a 100-year floodplain (Special Flood Hazard Area) requires elevated structures, the direct buffer is set to 0 by default. |
| **Protected Area Buffer**| **0 feet** | Border exclusion. Avoids encroachment on municipal parks, wildlife habitats, and conservation zones. |

---

## 4. Database Schema & PostGIS Setup

The database schema is structured to optimize spatial operations. Below is the PostGIS setup schema (`backend/database/schema.sql`):

```sql
-- Enable PostGIS extension
CREATE EXTENSION IF NOT EXISTS postgis;

-- Setback configurations table
CREATE TABLE setback_config (
    key VARCHAR(50) PRIMARY KEY,
    value DOUBLE PRECISION NOT NULL,
    description VARCHAR(255)
);

-- Parcels table
CREATE TABLE parcels (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100),
    geom GEOMETRY(Geometry, 4326) NOT NULL,
    total_area_acres DOUBLE PRECISION
);

-- Spatial index on parcels geometry
CREATE INDEX idx_parcels_geom ON parcels USING GIST (geom);

-- Constraints table
CREATE TABLE constraints (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100),
    type VARCHAR(50) NOT NULL,
    geom GEOMETRY(Geometry, 4326) NOT NULL
);

-- Spatial and standard indexes on constraints
CREATE INDEX idx_constraints_geom ON constraints USING GIST (geom);
CREATE INDEX idx_constraints_type ON constraints(type);

-- Manual edits table
CREATE TABLE manual_edits (
    id SERIAL PRIMARY KEY,
    parcel_id INTEGER NOT NULL REFERENCES parcels(id) ON DELETE CASCADE,
    edit_type VARCHAR(20) NOT NULL, -- 'exclude', 'restore'
    geom GEOMETRY(Geometry, 4326) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Spatial and relational indexes on manual edits
CREATE INDEX idx_manual_edits_geom ON manual_edits USING GIST (geom);
CREATE INDEX idx_manual_edits_parcel_id ON manual_edits(parcel_id);
```

---

## 5. Backend REST API Documentation

FastAPI exposes standard, documented REST endpoints.

| Method | Endpoint | Request Body / Query | Description |
| :--- | :--- | :--- | :--- |
| **GET** | `/api/health` | None | Returns backend status and PostGIS DB connection status. |
| **GET** | `/api/setbacks` | None | Fetches the current default setbacks in feet. |
| **PUT** | `/api/setbacks` | `SetbacksInput` (JSON) | Updates setbacks configuration. |
| **GET** | `/api/parcel/list` | None | Retrieves a list of available parcels (IDs and names). |
| **GET** | `/api/parcel/all-geojson`| None | Retrieves all parcel boundaries as a GeoJSON FeatureCollection. |
| **GET** | `/api/parcel/{id}` | None | Retrieves geometry and properties for a specific parcel. |
| **GET** | `/api/constraints` | `parcel_id` (optional query) | Retrieves all constraints as GeoJSON. |
| **POST** | `/api/analyze` | `AnalyzeRequest` (JSON) | Re-calculates and returns buildable vs excluded boundaries/acreages. |
| **POST** | `/api/exclude-area` | `ExcludeAreaRequest` (JSON)| Subtracts drawn geometry, records exclusion, and returns updated metrics. |
| **POST** | `/api/restore-area` | `RestoreAreaRequest` (JSON)| Adds back drawn geometry, records restoration, and returns updated metrics. |
| **POST** | `/api/clear-edits` | `{ "parcel_id": int }` | Clears all manual drawings. |

---

## 6. Performance, Spatial Indexing, & Scaling

### Scaling Limitations
Processing thousands of complex parcel vectors alongside massive environmental overlay shapefiles poses risks of:
1.  **Memory exhaustion**: Loading massive datasets (e.g. statewide wetlands) into python RAM will crash standard web servers.
2.  **Processor Bottlenecks**: Buffer and difference calculations are $O(N^2)$ geometry intersections.
3.  **Network lag**: Sending multi-megabyte GeoJSON polygons to the frontend causes map rendering freezes.

### Implementation Optimizations
We implement the following design choices to ensure scalable operations:
*   **Database-Level Bounding Box Filtering**: Instead of loading all constraint features into GeoPandas, we filter features using a spatial index in the PostgreSQL database:
    `WHERE ST_Intersects(c.geom, p.geom)`
    This narrows down constraints from millions to just the few intersecting the parcel, keeping memory footprint constant.
*   **Spatial Indexing (GIST)**: All geometry tables use Generalized Search Tree (`GIST`) indexing, enabling PostgreSQL to execute spatial intersections in $O(\log N)$ time.
*   **GeoJSON Simplification**: Geometries are validated (`ensure_valid` / `.buffer(0)`) and simplified dynamically if vertex count is excessive.
*   **Layer Caching**: Setbacks are cached in the database. Vector layers can be cached at the API gateway layer or cached inside local storage on the client.

---

## 7. Setup & Run Instructions (Docker Compose)

The easiest way to run the entire stack is using Docker Compose, which installs Python, Node, and PostGIS packages inside sandboxed containers automatically.

### Prerequisites
-   [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed and running.

### Quick Start
1.  **Clone the Repository** and navigate to the project directory:
    ```bash
    cd c:/Users/GYANESH SHUKLA/OneDrive/Desktop/interview
    ```
2.  **Start Multi-Container Stack**:
    ```bash
    docker-compose up -d --build
    ```
3.  **Database Auto-Seeding**:
    On startup, the backend container will automatically run the schema and seed the database using real OpenStreetMap (OSM) data for a section in Austin, Texas. (If offline, it falls back to a procedural lot generator).
4.  **Access the Dashboard**:
    -   **Frontend SPA**: Open [http://localhost:5173](http://localhost:5173) in your browser.
    -   **API Swagger Docs**: Open [http://localhost:8000/docs](http://localhost:8000/docs) to view/test endpoints.
5.  **Shutdown**:
    ```bash
    docker-compose down -v
    ```

---

## 8. Deployment Guide

To deploy this application to a production cloud environment, follow this pipeline:

### 1. Database Tier (PostgreSQL + PostGIS)
-   Deploy using a managed service like **AWS RDS for PostgreSQL** or **GCP Cloud SQL**, enabling the PostGIS extension.
-   Configure daily backups, multi-AZ high availability, and auto-scaling storage.

### 2. Backend API Service (FastAPI)
-   Deploy FastAPI inside a container service like **AWS ECS (Fargate)** or **GCP Cloud Run**.
-   Configure auto-scaling based on CPU/Memory usage.
-   Use **Gunicorn** with multiple **Uvicorn workers** inside the Docker container to handle concurrent network connections:
    `gunicorn app.main:app -w 4 -k uvicorn.workers.UvicornWorker -b 0.0.0.0:8000`

### 3. Frontend Web Client (React)
-   Compile production bundle: `npm run build` inside `./frontend`. This generates static HTML/JS/CSS assets inside `./frontend/dist`.
-   Deploy static assets directly to an object storage bucket (e.g. **AWS S3** or **GCS Bucket**).
-   Distribute assets using a Global Content Delivery Network (CDN) like **AWS CloudFront** or **Cloudflare** to minimize latency and offload static assets delivery.

### 4. Networking & SSL Security
-   Route all traffic through a Load Balancer (ALB) enforcing HTTPS/SSL (using Let's Encrypt or AWS Certificate Manager).
-   Restrict the CORS origins in `main.py` strictly to the production domain.
