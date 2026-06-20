const API_BASE_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '');

export interface Setbacks {
  wetland_buffer: number;
  transmission_buffer: number;
  building_buffer: number;
  flood_buffer: number;
  protected_buffer: number;
}

export interface ParcelListItem {
  id: number;
  name: string;
  total_area_acres: number;
}

export interface ParcelDetail {
  id: number;
  name: string;
  total_area_acres: number;
  geojson: any; // GeoJSON geometry or feature
}

export interface AnalysisBreakdown {
  wetlands: number;
  flood_zones: number;
  transmission_lines: number;
  buildings: number;
  protected_areas: number;
}

export interface AnalysisResponse {
  total_area_acres: number;
  excluded_area_acres: number;
  buildable_area_acres: number;
  breakdown: AnalysisBreakdown;
  buildable_geojson: any;
  excluded_geojson: any;
}

export interface HealthStatus {
  status: string;
  database: string;
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const url = `${API_BASE_URL}${path}`;
  const response = await fetch(url, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(options?.headers || {}),
    },
  });

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));
    throw new Error(errorData.detail || `HTTP error! status: ${response.status}`);
  }

  return response.json() as Promise<T>;
}

export const apiService = {
  checkHealth: (): Promise<HealthStatus> => {
    return request<HealthStatus>('/api/health');
  },

  getSetbacks: (): Promise<Setbacks> => {
    return request<Setbacks>('/api/setbacks');
  },

  updateSetbacks: (setbacks: Setbacks): Promise<Setbacks> => {
    return request<Setbacks>('/api/setbacks', {
      method: 'PUT',
      body: JSON.stringify(setbacks),
    });
  },

  getParcels: (): Promise<ParcelListItem[]> => {
    return request<ParcelListItem[]>('/api/parcel/list');
  },

  getAllParcelsGeoJSON: (): Promise<any> => {
    return request<any>('/api/parcel/all-geojson');
  },

  getParcel: (id: number): Promise<ParcelDetail> => {
    return request<ParcelDetail>(`/api/parcel/${id}`);
  },

  getConstraints: (parcelId?: number): Promise<any> => {
    const path = parcelId ? `/api/constraints?parcel_id=${parcelId}` : '/api/constraints';
    return request<any>(path);
  },

  analyzeParcel: (parcelId: number, setbacks?: Setbacks): Promise<AnalysisResponse> => {
    return request<AnalysisResponse>('/api/analyze', {
      method: 'POST',
      body: JSON.stringify({ parcel_id: parcelId, setbacks }),
    });
  },

  excludeArea: (parcelId: number, geojson: any): Promise<AnalysisResponse> => {
    return request<AnalysisResponse>('/api/exclude-area', {
      method: 'POST',
      body: JSON.stringify({ parcel_id: parcelId, geojson }),
    });
  },

  restoreArea: (parcelId: number, geojson: any): Promise<AnalysisResponse> => {
    return request<AnalysisResponse>('/api/restore-area', {
      method: 'POST',
      body: JSON.stringify({ parcel_id: parcelId, geojson }),
    });
  },

  clearEdits: (parcelId: number): Promise<AnalysisResponse> => {
    return request<AnalysisResponse>('/api/clear-edits', {
      method: 'POST',
      body: JSON.stringify({ parcel_id: parcelId }),
    });
  },
};
