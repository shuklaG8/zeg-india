import React, { useState, useEffect } from 'react';
import { apiService } from './services/api';
import type { Setbacks, ParcelListItem, AnalysisResponse, ParcelDetail } from './services/api';
import { Controls } from './components/Controls';
import { StatsPanel } from './components/StatsPanel';
import { MapContainer } from './components/MapContainer';
import { RefreshCw } from 'lucide-react';

export const App: React.FC = () => {
  // Global GIS App State
  const [parcels, setParcels] = useState<ParcelListItem[]>([]);
  const [allParcelsGeoJSON, setAllParcelsGeoJSON] = useState<any>(null);
  const [selectedParcelId, setSelectedParcelId] = useState<number | null>(null);
  const [parcelDetail, setParcelDetail] = useState<ParcelDetail | null>(null);
  const [analysis, setAnalysis] = useState<AnalysisResponse | null>(null);
  const [constraintsGeoJSON, setConstraintsGeoJSON] = useState<any>(null);
  const [dbConnected, setDbConnected] = useState<boolean>(true);
  
  // Controls state
  const [setbacks, setSetbacks] = useState<Setbacks>({
    wetland_buffer: 50,
    transmission_buffer: 100,
    building_buffer: 25,
    flood_buffer: 0,
    protected_buffer: 0,
  });
  
  const [visibleLayers, setVisibleLayers] = useState<Record<string, boolean>>({
    wetlands: true,
    flood_zones: true,
    transmission_lines: true,
    buildings: true,
    protected_areas: true,
  });

  const [activeDrawTool, setActiveDrawTool] = useState<'exclude' | 'restore' | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [toast, setToast] = useState<{ message: string; type: 'success' | 'error' | 'info' } | null>(null);

  // Auto-close toasts
  useEffect(() => {
    if (toast) {
      const timer = setTimeout(() => setToast(null), 4000);
      return () => clearTimeout(timer);
    }
  }, [toast]);

  // Toast trigger helper
  const showToast = (message: string, type: 'success' | 'error' | 'info' = 'info') => {
    setToast({ message, type });
  };

  // 1. Initial Load - Fetch parcels list, all background geometries, setbacks configuration, and health check
  useEffect(() => {
    const initApp = async () => {
      setLoading(true);
      try {
        // Check API and Database Health
        const health = await apiService.checkHealth();
        setDbConnected(health.database === 'connected');
        if (health.database !== 'connected') {
          showToast('Database is not connected. Verify PostGIS service status.', 'error');
        }

        // Fetch parcels
        const parcelList = await apiService.getParcels();
        setParcels(parcelList);

        // Fetch background parcel outlines
        const allGeoms = await apiService.getAllParcelsGeoJSON();
        setAllParcelsGeoJSON(allGeoms);

        // Fetch saved setbacks
        const savedSetbacks = await apiService.getSetbacks();
        setSetbacks(savedSetbacks);

        // Auto-select first parcel if available
        if (parcelList.length > 0) {
          handleSelectParcel(parcelList[0].id);
        }
      } catch (err: any) {
        console.error('App init failed:', err);
        setDbConnected(false);
        showToast(`Failed to load app data: ${err.message}`, 'error');
      } finally {
        setLoading(false);
      }
    };

    initApp();
  }, []);

  // 2. Select Active Parcel - Fetch details, intersecting constraints, and run analysis
  const handleSelectParcel = async (id: number) => {
    setSelectedParcelId(id);
    setLoading(true);
    // De-activate drawing state
    setActiveDrawTool(null);
    try {
      // Fetch details (boundary)
      const detail = await apiService.getParcel(id);
      setParcelDetail(detail);

      // Fetch constraints intersecting this parcel
      const constraints = await apiService.getConstraints(id);
      setConstraintsGeoJSON(constraints);

      // Fetch current database setbacks config
      const currentSetbacks = await apiService.getSetbacks();
      setSetbacks(currentSetbacks);

      // Run buildable land analysis
      const analysisResult = await apiService.analyzeParcel(id, currentSetbacks);
      setAnalysis(analysisResult);
      showToast(`Loaded parcel "${detail.name}" successfully!`, 'success');
    } catch (err: any) {
      console.error('Failed to load parcel:', err);
      showToast(`Error loading parcel details: ${err.message}`, 'error');
    } finally {
      setLoading(false);
    }
  };

  // 3. Slider updates - update state immediately for responsive slider rendering
  const handleUpdateSetback = (key: keyof Setbacks, value: number) => {
    setSetbacks((prev) => ({
      ...prev,
      [key]: value,
    }));
  };

  // 4. Save setbacks and trigger analysis re-run on slider release
  const handleApplySetbacks = async () => {
    if (!selectedParcelId) return;
    setLoading(true);
    try {
      // Save updated setbacks to the database
      const updated = await apiService.updateSetbacks(setbacks);
      setSetbacks(updated);

      // Re-run analysis
      const analysisResult = await apiService.analyzeParcel(selectedParcelId, updated);
      setAnalysis(analysisResult);
      showToast('Setbacks saved. Calculations updated!', 'success');
    } catch (err: any) {
      console.error('Failed to update setbacks:', err);
      showToast(`Failed to update analysis: ${err.message}`, 'error');
    } finally {
      setLoading(false);
    }
  };

  // 5. Toggle layer visibilities
  const handleToggleLayer = (layerKey: string) => {
    setVisibleLayers((prev) => ({
      ...prev,
      [layerKey]: !prev[layerKey],
    }));
  };

  // 6. Receive finished drawn geometry
  const handleDrawFinished = async (drawnFeature: any) => {
    if (!selectedParcelId || !activeDrawTool) return;
    setLoading(true);
    const mode = activeDrawTool;
    setActiveDrawTool(null); // Reset tool state
    try {
      let analysisResult;
      if (mode === 'exclude') {
        analysisResult = await apiService.excludeArea(selectedParcelId, drawnFeature);
        showToast('Subtracted drawn area from buildable land!', 'success');
      } else {
        analysisResult = await apiService.restoreArea(selectedParcelId, drawnFeature);
        showToast('Restored drawn area to buildable land!', 'success');
      }
      setAnalysis(analysisResult);
    } catch (err: any) {
      console.error('Failed to record manual edit:', err);
      showToast(`Drawing operation failed: ${err.message}`, 'error');
    } finally {
      setLoading(false);
    }
  };

  // 7. Clear all manual edits
  const handleClearEdits = async () => {
    if (!selectedParcelId) return;
    if (!window.confirm('Are you sure you want to clear all manual adjustments for this parcel?')) return;
    setLoading(true);
    try {
      const analysisResult = await apiService.clearEdits(selectedParcelId);
      setAnalysis(analysisResult);
      showToast('Cleared all manual modifications!', 'success');
    } catch (err: any) {
      console.error('Failed to clear edits:', err);
      showToast(`Failed to clear manual edits: ${err.message}`, 'error');
    } finally {
      setLoading(false);
    }
  };

  // Manual trigger for database re-seeding
  const handleRecheckStatus = async () => {
    setLoading(true);
    try {
      const health = await apiService.checkHealth();
      setDbConnected(health.database === 'connected');
      showToast(`Server status check completed: ${health.database}`, health.database === 'connected' ? 'success' : 'error');
    } catch (err: any) {
      setDbConnected(false);
      showToast(`Server is unreachable: ${err.message}`, 'error');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="app-container">
      {/* Header Bar */}
      <header className="app-header">
        <div className="brand">
          <div className="brand-logo">G</div>
          <div>
            <h1 className="brand-title">Terralyze GIS</h1>
            <span className="brand-subtitle">Buildable Land Analytics</span>
          </div>
        </div>
        
        <div style={{ display: 'flex', alignItems: 'center', gap: '15px' }}>
          <button 
            className="tool-button" 
            onClick={handleRecheckStatus}
            style={{ padding: '6px 12px', fontSize: '12px' }}
          >
            <RefreshCw size={14} className={loading ? 'spin' : ''} />
            Status
          </button>
          
          <div className="db-status">
            <span className={`status-dot ${!dbConnected ? 'error' : ''}`}></span>
            <span>PostGIS Database: {dbConnected ? 'Connected' : 'Disconnected'}</span>
          </div>
        </div>
      </header>

      {/* Main Workspace */}
      <div className="main-workspace">
        {/* Left Sidebar */}
        <div className="sidebar" style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
          {/* Controls */}
          <div style={{ flex: 1, overflowY: 'auto' }}>
            <Controls
              parcels={parcels}
              selectedParcelId={selectedParcelId}
              onSelectParcel={handleSelectParcel}
              setbacks={setbacks}
              onUpdateSetback={handleUpdateSetback}
              onApplySetbacks={handleApplySetbacks}
              visibleLayers={visibleLayers}
              onToggleLayer={handleToggleLayer}
              activeDrawTool={activeDrawTool}
              onSelectDrawTool={setActiveDrawTool}
              onClearEdits={handleClearEdits}
            />
            {/* Statistics */}
            <StatsPanel analysis={analysis} loading={loading} />
          </div>
        </div>

        {/* Interactive Map Container */}
        <MapContainer
          selectedParcelId={selectedParcelId}
          parcelGeoJSON={parcelDetail?.geojson}
          buildableGeoJSON={analysis?.buildable_geojson}
          excludedGeoJSON={analysis?.excluded_geojson}
          constraintsGeoJSON={constraintsGeoJSON}
          allParcelsGeoJSON={allParcelsGeoJSON}
          visibleLayers={visibleLayers}
          activeDrawTool={activeDrawTool}
          onDrawFinished={handleDrawFinished}
          onSelectParcel={handleSelectParcel}
        />

        {/* Global Loading Spinner */}
        {loading && (
          <div className="loading-overlay">
            <div className="spinner"></div>
            <p style={{ fontWeight: 600, letterSpacing: '0.05em' }}>PROCESSING SPATIAL LAYERS...</p>
          </div>
        )}

        {/* Toast Notification Popup */}
        {toast && (
          <div className="toast-container">
            <div className="toast">
              <span className={`status-dot ${toast.type === 'error' ? 'error' : ''}`}></span>
              <span>{toast.message}</span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
export default App;
