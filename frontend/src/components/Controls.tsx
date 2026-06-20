import React from 'react';
import type { Setbacks, ParcelListItem } from '../services/api';
import { 
  Sliders, 
  Layers, 
  MapPin, 
  PenTool, 
  RotateCcw
} from 'lucide-react';

interface ControlsProps {
  parcels: ParcelListItem[];
  selectedParcelId: number | null;
  onSelectParcel: (id: number) => void;
  
  setbacks: Setbacks;
  onUpdateSetback: (key: keyof Setbacks, value: number) => void;
  onApplySetbacks: () => void;
  
  visibleLayers: Record<string, boolean>;
  onToggleLayer: (layerKey: string) => void;
  
  activeDrawTool: 'exclude' | 'restore' | null;
  onSelectDrawTool: (tool: 'exclude' | 'restore' | null) => void;
  onClearEdits: () => void;
}

export const Controls: React.FC<ControlsProps> = ({
  parcels,
  selectedParcelId,
  onSelectParcel,
  setbacks,
  onUpdateSetback,
  onApplySetbacks,
  visibleLayers,
  onToggleLayer,
  activeDrawTool,
  onSelectDrawTool,
  onClearEdits,
}) => {
  return (
    <div className="sidebar">
      {/* 1. Parcel Selection */}
      <div className="sidebar-section">
        <h3 className="section-title">
          <MapPin size={18} className="text-accent" />
          Select Target Parcel
        </h3>
        <div className="select-wrapper">
          <label htmlFor="parcel-select">Active Property Boundary</label>
          <select
            id="parcel-select"
            value={selectedParcelId || ''}
            onChange={(e) => onSelectParcel(Number(e.target.value))}
          >
            <option value="" disabled>-- Select a Parcel --</option>
            {parcels.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({p.total_area_acres} ac)
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* 2. Configurable Setbacks */}
      <div className="sidebar-section">
        <div className="flex justify-between items-center mb-4">
          <h3 className="section-title" style={{ margin: 0 }}>
            <Sliders size={18} className="text-accent" />
            Configurable Setbacks
          </h3>
        </div>
        <div className="slider-group">
          {/* Wetlands */}
          <div className="slider-item">
            <div className="slider-label-row">
              <span className="slider-name">Wetlands Setback</span>
              <span className="slider-value">{setbacks.wetland_buffer} ft</span>
            </div>
            <input
              type="range"
              min="0"
              max="200"
              step="5"
              value={setbacks.wetland_buffer}
              onChange={(e) => onUpdateSetback('wetland_buffer', Number(e.target.value))}
              onMouseUp={onApplySetbacks}
              onTouchEnd={onApplySetbacks}
            />
          </div>

          {/* Transmission Lines */}
          <div className="slider-item">
            <div className="slider-label-row">
              <span className="slider-name">Transmission Easement</span>
              <span className="slider-value">{setbacks.transmission_buffer} ft</span>
            </div>
            <input
              type="range"
              min="0"
              max="300"
              step="10"
              value={setbacks.transmission_buffer}
              onChange={(e) => onUpdateSetback('transmission_buffer', Number(e.target.value))}
              onMouseUp={onApplySetbacks}
              onTouchEnd={onApplySetbacks}
            />
          </div>

          {/* Building Footprints */}
          <div className="slider-item">
            <div className="slider-label-row">
              <span className="slider-name">Building Buffer</span>
              <span className="slider-value">{setbacks.building_buffer} ft</span>
            </div>
            <input
              type="range"
              min="0"
              max="100"
              step="5"
              value={setbacks.building_buffer}
              onChange={(e) => onUpdateSetback('building_buffer', Number(e.target.value))}
              onMouseUp={onApplySetbacks}
              onTouchEnd={onApplySetbacks}
            />
          </div>

          {/* FEMA Flood zones */}
          <div className="slider-item">
            <div className="slider-label-row">
              <span className="slider-name">FEMA Flood Buffer</span>
              <span className="slider-value">{setbacks.flood_buffer} ft</span>
            </div>
            <input
              type="range"
              min="0"
              max="150"
              step="5"
              value={setbacks.flood_buffer}
              onChange={(e) => onUpdateSetback('flood_buffer', Number(e.target.value))}
              onMouseUp={onApplySetbacks}
              onTouchEnd={onApplySetbacks}
            />
          </div>

          {/* Protected Areas */}
          <div className="slider-item">
            <div className="slider-label-row">
              <span className="slider-name">Protected Area Setback</span>
              <span className="slider-value">{setbacks.protected_buffer} ft</span>
            </div>
            <input
              type="range"
              min="0"
              max="200"
              step="10"
              value={setbacks.protected_buffer}
              onChange={(e) => onUpdateSetback('protected_buffer', Number(e.target.value))}
              onMouseUp={onApplySetbacks}
              onTouchEnd={onApplySetbacks}
            />
          </div>
        </div>
      </div>

      {/* 3. Layer Toggles */}
      <div className="sidebar-section">
        <h3 className="section-title">
          <Layers size={18} className="text-accent" />
          Map Layer Visibility
        </h3>
        <div className="layer-toggles">
          <div className="toggle-item" onClick={() => onToggleLayer('wetlands')}>
            <span className="toggle-label">
              <span className="layer-dot" style={{ backgroundColor: 'var(--wetlands-color)' }} />
              Wetlands Layer
            </span>
            <label className="switch" onClick={(e) => e.stopPropagation()}>
              <input
                type="checkbox"
                checked={visibleLayers.wetlands}
                onChange={() => onToggleLayer('wetlands')}
              />
              <span className="slider-switch"></span>
            </label>
          </div>

          <div className="toggle-item" onClick={() => onToggleLayer('flood_zones')}>
            <span className="toggle-label">
              <span className="layer-dot" style={{ backgroundColor: 'var(--flood-zones-color)' }} />
              Flood Zones Layer
            </span>
            <label className="switch" onClick={(e) => e.stopPropagation()}>
              <input
                type="checkbox"
                checked={visibleLayers.flood_zones}
                onChange={() => onToggleLayer('flood_zones')}
              />
              <span className="slider-switch"></span>
            </label>
          </div>

          <div className="toggle-item" onClick={() => onToggleLayer('transmission_lines')}>
            <span className="toggle-label">
              <span className="layer-dot" style={{ backgroundColor: 'var(--transmission-lines-color)' }} />
              Transmission Easements
            </span>
            <label className="switch" onClick={(e) => e.stopPropagation()}>
              <input
                type="checkbox"
                checked={visibleLayers.transmission_lines}
                onChange={() => onToggleLayer('transmission_lines')}
              />
              <span className="slider-switch"></span>
            </label>
          </div>

          <div className="toggle-item" onClick={() => onToggleLayer('buildings')}>
            <span className="toggle-label">
              <span className="layer-dot" style={{ backgroundColor: 'var(--buildings-color)' }} />
              Building Footprints
            </span>
            <label className="switch" onClick={(e) => e.stopPropagation()}>
              <input
                type="checkbox"
                checked={visibleLayers.buildings}
                onChange={() => onToggleLayer('buildings')}
              />
              <span className="slider-switch"></span>
            </label>
          </div>

          <div className="toggle-item" onClick={() => onToggleLayer('protected_areas')}>
            <span className="toggle-label">
              <span className="layer-dot" style={{ backgroundColor: 'var(--protected-areas-color)' }} />
              Protected Natural Reserves
            </span>
            <label className="switch" onClick={(e) => e.stopPropagation()}>
              <input
                type="checkbox"
                checked={visibleLayers.protected_areas}
                onChange={() => onToggleLayer('protected_areas')}
              />
              <span className="slider-switch"></span>
            </label>
          </div>
        </div>
      </div>

      {/* 4. Manual Map Editing */}
      <div className="sidebar-section">
        <h3 className="section-title">
          <PenTool size={18} className="text-accent" />
          Interactive Drawings
        </h3>
        <p style={{ fontSize: '12px', color: 'var(--text-secondary)', marginBottom: '14px' }}>
          Draw shapes directly on the parcel to customize calculations.
        </p>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
          <div style={{ display: 'flex', gap: '10px' }}>
            <button
              onClick={() => onSelectDrawTool(activeDrawTool === 'exclude' ? null : 'exclude')}
              className={`tool-button ${activeDrawTool === 'exclude' ? 'active' : ''}`}
              style={{ flex: 1, justifyContent: 'center' }}
              disabled={!selectedParcelId}
            >
              Exclude Area
            </button>
            <button
              onClick={() => onSelectDrawTool(activeDrawTool === 'restore' ? null : 'restore')}
              className={`tool-button ${activeDrawTool === 'restore' ? 'active' : ''}`}
              style={{ flex: 1, justifyContent: 'center' }}
              disabled={!selectedParcelId}
            >
              Restore Area
            </button>
          </div>
          <button
            onClick={onClearEdits}
            className="tool-button danger"
            style={{ justifyContent: 'center' }}
            disabled={!selectedParcelId}
          >
            <RotateCcw size={14} />
            Reset Manual Drawings
          </button>
        </div>
      </div>
    </div>
  );
};
