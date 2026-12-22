export interface DbCollectionOverview {
  name: string;
  type: string;
  count: number;
  timeseries?: { timeField: string; metaField: string; granularity: string } | null;
  validation_level?: string | null;
  required_fields: string[];
  indexes: {
    name: string;
    keys: Record<string, any>;
    unique: boolean;
    sparse: boolean;
    partial?: Record<string, any> | null;
  }[];
}

export interface DbOverview {
  database: string;
  mongodb_version: string;
  replica_set: string;
  total_collections: number;
  total_documents: number;
  collections: DbCollectionOverview[];
}

export interface QueryMeta {
  query_id: string;
  title: string;
  kid_explanation: string;
  db_concept: string;
  collections: string[];
  operators: string[];
  viva_qa: { q: string; a: string }[];
  lens: string;
}

export interface ExplainStats {
  scan_type: string;
  stages?: string[];
  execution_time_ms: number;
  docs_examined: number;
  keys_examined: number;
  n_returned: number;
}

export interface QueryEnvelope<T = Record<string, any>> {
  query_id: string;
  meta: QueryMeta;
  count: number;
  data: T[];
  summary: Record<string, any>;
  pipeline: Record<string, any>[];
  explain_stats: ExplainStats | null;
}

export interface LiveAlert {
  id: string;
  kind: 'critical_issue' | 'issue_resolved' | 'pollution_spike';
  source: string;
  title: string;
  corridor: string;
  severity: number;
  timestamp: string;
}

export interface GeoFeature {
  type: 'Feature';
  id: string;
  geometry: {
    type: 'Point' | 'LineString' | 'Polygon';
    coordinates: any;
  };
  properties: {
    asset_id: string;
    name: string;
    category: 'road' | 'hospital' | 'school' | 'ward' | 'depot' | 'drain';
    corridor: string;
    status: string;
    connected_asset_ids: string[];
    attributes: Record<string, any>;
  };
}

export interface StationInfo {
  station_id: string;
  name: string;
  corridor: string;
  zone_name: string;
  location: { type: 'Point'; coordinates: [number, number] };
  installed_sensors: { type: string; unit: string; calibration_date: string }[];
  active: boolean;
  latest_reading: {
    pm25: number;
    co_ppm: number;
    temp_c: number;
    humidity: number;
    rainfall_mm: number;
    timestamp: string;
    metadata: { source_id: string };
  } | null;
}

export interface IssueReport {
  report_id: string;
  title: string;
  category: 'pothole' | 'blocked_drain' | 'streetlight' | 'road_blockage';
  severity: number;
  location: { type: 'Point'; coordinates: [number, number] };
  linked_asset_id?: string | null;
  corridor: string;
  estimated_repair_hours?: number;
  created_at: string;
  resolved_at?: string | null;
  status: 'open' | 'in_progress' | 'resolved';
  source_id: string;
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      detail = body.detail || JSON.stringify(body);
    } catch {
      detail = await res.text();
    }
    throw new Error(detail);
  }
  return res.json();
}

export const api = {
  health: () => fetchJson<{ status: string; mongo_ok: boolean; packets_sent: number; simulator_enabled: boolean }>('/api/health'),
  getAssets: (corridor?: string) => {
    const qs = corridor && corridor !== 'All' ? `?corridor=${encodeURIComponent(corridor)}` : '';
    return fetchJson<{ type: 'FeatureCollection'; features: GeoFeature[] }>(`/api/assets${qs}`);
  },
  getStations: () => fetchJson<{ stations: StationInfo[] }>('/api/assets/stations'),
  getIssues: (status = 'open', corridor?: string) => {
    const params = new URLSearchParams({ status });
    if (corridor && corridor !== 'All') params.set('corridor', corridor);
    return fetchJson<{ issues: IssueReport[] }>(`/api/issues?${params.toString()}`);
  },
  createIssue: (payload: {
    title: string;
    category: string;
    severity: number;
    lon: number;
    lat: number;
    block_linked_road?: boolean;
  }) =>
    fetchJson<{ created: boolean; report_id: string; corridor: string; linked_asset_id: string }>('/api/issues', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  resolveIssue: (reportId: string, simulateFailure = false) =>
    fetchJson<{
      committed: boolean;
      rolled_back: boolean;
      reason?: string;
      issue_status_after_rollback?: string;
      linked_road_reopened?: string;
    }>(`/api/issues/${encodeURIComponent(reportId)}/resolve?simulate_failure=${simulateFailure}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ changed_by: 'Moaz Muhammad', note: 'Resolved via AbbottabadAds Dashboard' }),
    }),
  runQuery: <T = Record<string, any>>(qid: string, params: Record<string, string | number | boolean> = {}) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') sp.set(k, String(v));
    });
    return fetchJson<QueryEnvelope<T>>(`/api/queries/${qid}?${sp.toString()}`);
  },
  getQueryCatalog: () => fetchJson<{ queries: QueryMeta[] }>('/api/queries/catalog'),
  getDbOverview: () => fetchJson<DbOverview>('/api/queries/db-overview'),
  getSimulatorStatus: () =>
    fetchJson<{ enabled: boolean; interval_seconds: number; packets_sent: number; latest_snapshot: any[] }>('/api/simulator/status'),
  setSimulatorConfig: (enabled: boolean, interval_seconds: number) =>
    fetchJson('/api/simulator/config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enabled, interval_seconds }),
    }),
  injectReading: (payload: {
    station_id: string;
    pm25: number;
    co_ppm: number;
    vehicle_count: number;
    avg_speed_kmh: number;
    rainfall_mm: number;
  }) =>
    fetchJson<{ inserted: boolean; alert_triggered: boolean }>('/api/simulator/reading', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  rawInsert: (collection: 'issue_reports' | 'environment_readings', document: Record<string, any>) =>
    fetchJson<{ accepted: boolean }>('/api/simulator/raw-insert', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ collection, document }),
    }),
  triggerScenario: (name: 'monsoon_flood' | 'school_rush') =>
    fetchJson<{ scenario: string; message: string; report_id: string }>(`/api/simulator/scenario/${name}`, {
      method: 'POST',
    }),
  resetDemo: () => fetchJson<{ reset: boolean; message: string }>('/api/simulator/reset', { method: 'POST' }),
};
