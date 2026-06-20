import React from 'react';
import type { AnalysisResponse } from '../services/api';
import { BarChart3, AlertCircle } from 'lucide-react';

interface StatsPanelProps {
  analysis: AnalysisResponse | null;
  loading: boolean;
}

export const StatsPanel: React.FC<StatsPanelProps> = ({ analysis, loading }) => {
  if (loading && !analysis) {
    return (
      <div className="sidebar-section">
        <h3 className="section-title">
          <BarChart3 size={18} className="text-accent" />
          Acreage Analysis
        </h3>
        <div style={{ display: 'flex', justifyContent: 'center', padding: '40px 0' }}>
          <div className="spinner" style={{ width: '32px', height: '32px' }}></div>
        </div>
      </div>
    );
  }

  if (!analysis) {
    return (
      <div className="sidebar-section">
        <h3 className="section-title">
          <BarChart3 size={18} className="text-accent" />
          Acreage Analysis
        </h3>
        <div className="stat-card" style={{ borderStyle: 'dashed', alignItems: 'center', padding: '24px 16px', color: 'var(--text-secondary)' }}>
          <AlertCircle size={24} style={{ marginBottom: '8px', color: 'var(--color-parcel)' }} />
          <span style={{ fontSize: '13px', textAlign: 'center' }}>Select a parcel to compute spatial constraints and buildable area.</span>
        </div>
      </div>
    );
  }

  const { total_area_acres, excluded_area_acres, buildable_area_acres, breakdown } = analysis;

  // Calculate percentage coverage for each constraint relative to total parcel size
  const getPercentage = (val: number) => {
    if (!total_area_acres) return 0;
    return Math.min(100, Math.round((val / total_area_acres) * 100));
  };

  return (
    <div className="sidebar-section">
      <h3 className="section-title">
        <BarChart3 size={18} className="text-accent" />
        Acreage Analysis
      </h3>

      {/* Main Totals Cards */}
      <div className="stats-grid">
        {/* Total Parcel Area */}
        <div className="stat-card primary">
          <span className="stat-label">Total Parcel Area</span>
          <span className="stat-value parcel">
            {total_area_acres.toFixed(2)} <span>acres</span>
          </span>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
          {/* Buildable Land */}
          <div className="stat-card success">
            <span className="stat-label">Buildable Land</span>
            <span className="stat-value buildable">
              {buildable_area_acres.toFixed(2)} <span>ac</span>
            </span>
          </div>

          {/* Excluded Land */}
          <div className="stat-card danger">
            <span className="stat-label">Excluded Land</span>
            <span className="stat-value excluded">
              {excluded_area_acres.toFixed(2)} <span>ac</span>
            </span>
          </div>
        </div>
      </div>

      {/* Constraint Exclusions Breakdown */}
      <div style={{ marginTop: '24px' }}>
        <h4 className="legend-title" style={{ marginBottom: '16px' }}>Exclusion Breakdown (Acres)</h4>
        
        <div className="breakdown-list">
          {/* Wetlands */}
          <div className="breakdown-row">
            <div className="breakdown-header">
              <span style={{ fontWeight: 500 }}>Wetlands Setback</span>
              <span style={{ color: 'var(--text-primary)', fontWeight: 600 }}>
                {breakdown.wetlands.toFixed(2)} ac ({getPercentage(breakdown.wetlands)}%)
              </span>
            </div>
            <div className="breakdown-bar-bg">
              <div 
                className="breakdown-bar-fill" 
                style={{ 
                  width: `${getPercentage(breakdown.wetlands)}%`, 
                  backgroundColor: 'var(--wetlands-color)' 
                }} 
              />
            </div>
          </div>

          {/* Flood Zones */}
          <div className="breakdown-row">
            <div className="breakdown-header">
              <span style={{ fontWeight: 500 }}>FEMA Flood Plains</span>
              <span style={{ color: 'var(--text-primary)', fontWeight: 600 }}>
                {breakdown.flood_zones.toFixed(2)} ac ({getPercentage(breakdown.flood_zones)}%)
              </span>
            </div>
            <div className="breakdown-bar-bg">
              <div 
                className="breakdown-bar-fill" 
                style={{ 
                  width: `${getPercentage(breakdown.flood_zones)}%`, 
                  backgroundColor: 'var(--flood-zones-color)' 
                }} 
              />
            </div>
          </div>

          {/* Transmission lines */}
          <div className="breakdown-row">
            <div className="breakdown-header">
              <span style={{ fontWeight: 500 }}>Transmission Easements</span>
              <span style={{ color: 'var(--text-primary)', fontWeight: 600 }}>
                {breakdown.transmission_lines.toFixed(2)} ac ({getPercentage(breakdown.transmission_lines)}%)
              </span>
            </div>
            <div className="breakdown-bar-bg">
              <div 
                className="breakdown-bar-fill" 
                style={{ 
                  width: `${getPercentage(breakdown.transmission_lines)}%`, 
                  backgroundColor: 'var(--transmission-lines-color)' 
                }} 
              />
            </div>
          </div>

          {/* Buildings */}
          <div className="breakdown-row">
            <div className="breakdown-header">
              <span style={{ fontWeight: 500 }}>Building Footprints</span>
              <span style={{ color: 'var(--text-primary)', fontWeight: 600 }}>
                {breakdown.buildings.toFixed(2)} ac ({getPercentage(breakdown.buildings)}%)
              </span>
            </div>
            <div className="breakdown-bar-bg">
              <div 
                className="breakdown-bar-fill" 
                style={{ 
                  width: `${getPercentage(breakdown.buildings)}%`, 
                  backgroundColor: 'var(--buildings-color)' 
                }} 
              />
            </div>
          </div>

          {/* Protected Areas */}
          <div className="breakdown-row">
            <div className="breakdown-header">
              <span style={{ fontWeight: 500 }}>Protected Reserves</span>
              <span style={{ color: 'var(--text-primary)', fontWeight: 600 }}>
                {breakdown.protected_areas.toFixed(2)} ac ({getPercentage(breakdown.protected_areas)}%)
              </span>
            </div>
            <div className="breakdown-bar-bg">
              <div 
                className="breakdown-bar-fill" 
                style={{ 
                  width: `${getPercentage(breakdown.protected_areas)}%`, 
                  backgroundColor: 'var(--protected-areas-color)' 
                }} 
              />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
