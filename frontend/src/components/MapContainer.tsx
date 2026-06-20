import React, { useEffect, useRef } from 'react';
import maplibregl from 'maplibre-gl';
import MapboxDraw from '@mapbox/mapbox-gl-draw';
import turfBbox from '@turf/bbox';


import 'maplibre-gl/dist/maplibre-gl.css';
import '@mapbox/mapbox-gl-draw/dist/mapbox-gl-draw.css';

interface MapContainerProps {
  selectedParcelId: number | null;
  parcelGeoJSON: any;
  buildableGeoJSON: any;
  excludedGeoJSON: any;
  constraintsGeoJSON: any;
  allParcelsGeoJSON: any; // FeatureCollection of all parcels
  visibleLayers: Record<string, boolean>;
  activeDrawTool: 'exclude' | 'restore' | null;
  onDrawFinished: (geometry: any) => void;
  onSelectParcel: (id: number) => void;
}

export const MapContainer: React.FC<MapContainerProps> = ({
  parcelGeoJSON,
  buildableGeoJSON,
  excludedGeoJSON,
  constraintsGeoJSON,
  allParcelsGeoJSON,
  visibleLayers,
  activeDrawTool,
  onDrawFinished,
  onSelectParcel,
}) => {
  const mapContainerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const drawRef = useRef<MapboxDraw | null>(null);

  // 1. Initialize Map
  useEffect(() => {
    if (!mapContainerRef.current) return;

    // Use CartoDB Dark Matter basemap (gorgeous, dark, and open source)
    const map = new maplibregl.Map({
      container: mapContainerRef.current,
      style: 'https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json',
      center: [-97.705, 30.305], // Centered around central Austin seeder area
      zoom: 13.5,
      maxZoom: 18,
      minZoom: 10,
    });

    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'bottom-left');

    // Initialize Mapbox Draw
    const draw = new MapboxDraw({
      displayControlsDefault: false,
      controls: {
        polygon: false,
        trash: false,
      },
      defaultMode: 'simple_select',
      styles: [
        // Custom draw styles for drawing feedback
        {
          id: 'gl-draw-polygon-fill-inactive',
          type: 'fill',
          filter: ['all', ['==', '$type', 'Polygon'], ['!=', 'mode', 'static']],
          paint: {
            'fill-color': '#6366f1',
            'fill-opacity': 0.2,
          },
        },
        {
          id: 'gl-draw-polygon-stroke-inactive',
          type: 'line',
          filter: ['all', ['==', '$type', 'Polygon'], ['!=', 'mode', 'static']],
          paint: {
            'line-color': '#6366f1',
            'line-width': 2,
            'line-dasharray': [2, 2],
          },
        },
        {
          id: 'gl-draw-polygon-stroke-active',
          type: 'line',
          filter: ['all', ['==', '$type', 'Polygon'], ['==', 'active', 'true']],
          paint: {
            'line-color': '#6366f1',
            'line-width': 3,
          },
        },
        {
          id: 'gl-draw-polygon-fill-active',
          type: 'fill',
          filter: ['all', ['==', '$type', 'Polygon'], ['==', 'active', 'true']],
          paint: {
            'fill-color': '#6366f1',
            'fill-opacity': 0.4,
          },
        },
        // Vertex point styling
        {
          id: 'gl-draw-polygon-and-line-vertex-active',
          type: 'circle',
          filter: ['all', ['==', 'meta', 'vertex'], ['==', 'active', 'true']],
          paint: {
            'circle-radius': 6,
            'circle-color': '#ffffff',
            'circle-stroke-color': '#6366f1',
            'circle-stroke-width': 2,
          },
        },
      ],
    });

    map.addControl(draw as any);
    drawRef.current = draw;
    mapRef.current = map;

    map.on('load', () => {
      // 1. All Parcels Background Layer (clickable)
      map.addSource('all-parcels', {
        type: 'geojson',
        data: allParcelsGeoJSON || { type: 'FeatureCollection', features: [] },
      });
      map.addLayer({
        id: 'all-parcels-layer-fill',
        type: 'fill',
        source: 'all-parcels',
        paint: {
          'fill-color': '#ffffff',
          'fill-opacity': 0.03,
        },
      });
      map.addLayer({
        id: 'all-parcels-layer-outline',
        type: 'line',
        source: 'all-parcels',
        paint: {
          'line-color': '#ffffff',
          'line-width': 1,
          'line-opacity': 0.25,
          'line-dasharray': [4, 4],
        },
      });

      // 2. Active Parcel Layers (Blue)
      map.addSource('active-parcel', {
        type: 'geojson',
        data: { type: 'FeatureCollection', features: [] },
      });
      map.addLayer({
        id: 'active-parcel-layer-outline',
        type: 'line',
        source: 'active-parcel',
        paint: {
          'line-color': '#06b6d4',
          'line-width': 3,
          'line-opacity': 0.9,
        },
      });
      map.addLayer({
        id: 'active-parcel-layer-glow',
        type: 'line',
        source: 'active-parcel',
        paint: {
          'line-color': '#06b6d4',
          'line-width': 8,
          'line-opacity': 0.2,
          'line-blur': 4,
        },
      });

      // 3. Excluded Area Layer (Red)
      map.addSource('excluded-area', {
        type: 'geojson',
        data: { type: 'FeatureCollection', features: [] },
      });
      map.addLayer({
        id: 'excluded-area-layer-fill',
        type: 'fill',
        source: 'excluded-area',
        paint: {
          'fill-color': '#f43f5e',
          'fill-opacity': 0.35,
        },
      });

      // 4. Buildable Area Layer (Green)
      map.addSource('buildable-area', {
        type: 'geojson',
        data: { type: 'FeatureCollection', features: [] },
      });
      map.addLayer({
        id: 'buildable-area-layer-fill',
        type: 'fill',
        source: 'buildable-area',
        paint: {
          'fill-color': '#10b981',
          'fill-opacity': 0.45,
        },
      });

      // 5. Constraints Source & Layers (Wetlands, Floods, Easements, Buildings, Parks)
      map.addSource('constraints-source', {
        type: 'geojson',
        data: { type: 'FeatureCollection', features: [] },
      });

      // Wetlands Layer (Blue translucent)
      map.addLayer({
        id: 'constraint-wetlands',
        type: 'fill',
        source: 'constraints-source',
        filter: ['==', ['get', 'type'], 'wetlands'],
        paint: {
          'fill-color': '#3b82f6',
          'fill-opacity': 0.25,
        },
      });

      // Flood Plains Layer (Amber translucent)
      map.addLayer({
        id: 'constraint-flood_zones',
        type: 'fill',
        source: 'constraints-source',
        filter: ['==', ['get', 'type'], 'flood_zones'],
        paint: {
          'fill-color': '#f59e0b',
          'fill-opacity': 0.25,
        },
      });

      // Transmission Easements (Pink fill outline)
      map.addLayer({
        id: 'constraint-transmission_lines',
        type: 'fill',
        source: 'constraints-source',
        filter: ['==', ['get', 'type'], 'transmission_lines'],
        paint: {
          'fill-color': '#ec4899',
          'fill-opacity': 0.3,
        },
      });

      // Buildings Layer (Purple fill with dark outline)
      map.addLayer({
        id: 'constraint-buildings',
        type: 'fill',
        source: 'constraints-source',
        filter: ['==', ['get', 'type'], 'buildings'],
        paint: {
          'fill-color': '#8b5cf6',
          'fill-opacity': 0.6,
          'fill-outline-color': '#4c1d95',
        },
      });

      // Protected Areas Layer (Greenish outline fill)
      map.addLayer({
        id: 'constraint-protected_areas',
        type: 'fill',
        source: 'constraints-source',
        filter: ['==', ['get', 'type'], 'protected_areas'],
        paint: {
          'fill-color': '#10b981',
          'fill-opacity': 0.18,
          'fill-outline-color': '#064e3b',
        },
      });

      // Apply initial layer visibilities
      Object.entries(visibleLayers).forEach(([key, visible]) => {
        const layerId = `constraint-${key}`;
        if (map.getLayer(layerId)) {
          map.setLayoutProperty(layerId, 'visibility', visible ? 'visible' : 'none');
        }
      });
    });

    // Handle Parcel Clicks directly on map
    map.on('click', 'all-parcels-layer-fill', (e) => {
      if (e.features && e.features.length > 0) {
        const id = e.features[0].id || e.features[0].properties?.id;
        if (id) {
          onSelectParcel(Number(id));
        }
      }
    });

    // Cursor pointers for interactions
    map.on('mouseenter', 'all-parcels-layer-fill', () => {
      map.getCanvas().style.cursor = 'pointer';
    });
    map.on('mouseleave', 'all-parcels-layer-fill', () => {
      map.getCanvas().style.cursor = '';
    });

    // Handle completed drawings
    map.on('draw.create', (e) => {
      if (e.features && e.features.length > 0) {
        onDrawFinished(e.features[0]);
      }
    });

    return () => {
      map.remove();
    };
  }, []);

  // 2. Monitor and apply data updates to layers
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;

    // Update all background parcels
    const allParcelsSrc = map.getSource('all-parcels') as maplibregl.GeoJSONSource;
    if (allParcelsSrc) {
      allParcelsSrc.setData(allParcelsGeoJSON || { type: 'FeatureCollection', features: [] });
    }
  }, [allParcelsGeoJSON]);

  // 3. Update active parcel and stats layers
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;

    const parcelSrc = map.getSource('active-parcel') as maplibregl.GeoJSONSource;
    if (parcelSrc) {
      parcelSrc.setData(parcelGeoJSON || { type: 'FeatureCollection', features: [] });
    }

    const buildableSrc = map.getSource('buildable-area') as maplibregl.GeoJSONSource;
    if (buildableSrc) {
      buildableSrc.setData(buildableGeoJSON || { type: 'FeatureCollection', features: [] });
    }

    const excludedSrc = map.getSource('excluded-area') as maplibregl.GeoJSONSource;
    if (excludedSrc) {
      excludedSrc.setData(excludedGeoJSON || { type: 'FeatureCollection', features: [] });
    }

    // Dynamic Zoom / Bounding box framing using Turf.js
    if (parcelGeoJSON && parcelGeoJSON.coordinates) {
      try {
        const bbox = turfBbox(parcelGeoJSON);
        map.fitBounds(bbox as [number, number, number, number], {
          padding: { top: 60, bottom: 60, left: 60, right: 60 },
          duration: 1000,
        });
      } catch (err) {
        console.error('Error fitting bounds to parcel:', err);
      }
    }
  }, [parcelGeoJSON, buildableGeoJSON, excludedGeoJSON]);

  // 4. Update constraints layer
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;

    const constraintsSrc = map.getSource('constraints-source') as maplibregl.GeoJSONSource;
    if (constraintsSrc) {
      constraintsSrc.setData(constraintsGeoJSON || { type: 'FeatureCollection', features: [] });
    }
  }, [constraintsGeoJSON]);

  // 5. Update layer visibilities dynamically
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;

    Object.entries(visibleLayers).forEach(([key, visible]) => {
      const layerId = `constraint-${key}`;
      if (map.getLayer(layerId)) {
        map.setLayoutProperty(layerId, 'visibility', visible ? 'visible' : 'none');
      }
    });
  }, [visibleLayers]);

  // 6. Handle Drawing Modes activation
  useEffect(() => {
    const map = mapRef.current;
    const draw = drawRef.current;
    if (!map || !draw) return;

    if (activeDrawTool === 'exclude' || activeDrawTool === 'restore') {
      map.getCanvas().style.cursor = 'crosshair';
      draw.deleteAll();
      draw.changeMode('draw_polygon');
    } else {
      map.getCanvas().style.cursor = '';
      draw.deleteAll();
      draw.changeMode('simple_select');
    }
  }, [activeDrawTool]);

  return (
    <div className="map-section">
      <div id="map" className="map-container" ref={mapContainerRef} />
      
      {/* Floating Tooltips or Indicators during Draw */}
      {activeDrawTool && (
        <div className="toast" style={{ position: 'absolute', top: '20px', left: '50%', transform: 'translateX(-50%)', bottom: 'auto' }}>
          <span className="status-dot"></span>
          <span>Click on the map to draw vertices. Double-click to finish the polygon to <b>{activeDrawTool}</b>.</span>
        </div>
      )}

      {/* Floating Map Legend */}
      <div className="map-legend glass-panel">
        <h4 className="legend-title">Map Legend</h4>
        <div className="legend-item">
          <span className="legend-color" style={{ backgroundColor: 'rgba(6, 182, 212, 0.95)', border: '1px solid #06b6d4' }} />
          <span>Parcel Boundary</span>
        </div>
        <div className="legend-item">
          <span className="legend-color" style={{ backgroundColor: 'rgba(16, 185, 129, 0.45)' }} />
          <span>Buildable Land</span>
        </div>
        <div className="legend-item">
          <span className="legend-color" style={{ backgroundColor: 'rgba(244, 63, 94, 0.35)' }} />
          <span>Excluded Land</span>
        </div>
      </div>
    </div>
  );
};
export default MapContainer;
