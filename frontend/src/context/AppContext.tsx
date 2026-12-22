import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { api, GeoFeature, IssueReport, LiveAlert, StationInfo } from '../api/client';

export type LensId = 'schema' | 'queries' | 'acid_map' | 'benchmarks';

export interface SelectedEntity {
  kind: 'road' | 'facility' | 'station' | 'issue';
  id: string;
  name: string;
  corridor: string;
  details: Record<string, any>;
}

interface AppContextValue {
  corridor: string;
  setCorridor: (c: string) => void;
  activeLens: LensId;
  setActiveLens: (l: LensId) => void;
  xrayMode: boolean;
  setXrayMode: (v: boolean) => void;
  dropPinMode: boolean;
  setDropPinMode: (v: boolean) => void;
  pendingDropCoords: [number, number] | null;
  setPendingDropCoords: (c: [number, number] | null) => void;
  selectedEntity: SelectedEntity | null;
  setSelectedEntity: (e: SelectedEntity | null) => void;
  highlightRadius: { coords: [number, number]; radiusM: number } | null;
  setHighlightRadius: (r: { coords: [number, number]; radiusM: number } | null) => void;
  cascadeHighlight: { originId: string; hops: Record<string, number> } | null;
  setCascadeHighlight: (c: { originId: string; hops: Record<string, number> } | null) => void;
  assets: GeoFeature[];
  stations: StationInfo[];
  openIssues: IssueReport[];
  simStatus: { enabled: boolean; interval_seconds: number; packets_sent: number };
  alerts: LiveAlert[];
  dismissAlert: (id: string) => void;
  refreshMapData: () => Promise<void>;
  dataVersion: number;
}

const AppContext = createContext<AppContextValue | null>(null);

export const CORRIDORS = ['All', 'Supply Bazaar', 'Mansehra Road', 'Kakul Road', 'Mandian', 'Jinnahabad'];

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [corridor, setCorridor] = useState<string>('All');
  const [activeLens, setActiveLens] = useState<LensId>('schema');
  const [xrayMode, setXrayMode] = useState<boolean>(true);
  const [dropPinMode, setDropPinMode] = useState<boolean>(false);
  const [pendingDropCoords, setPendingDropCoords] = useState<[number, number] | null>(null);
  const [selectedEntity, setSelectedEntity] = useState<SelectedEntity | null>(null);
  const [highlightRadius, setHighlightRadius] = useState<{ coords: [number, number]; radiusM: number } | null>(null);
  const [cascadeHighlight, setCascadeHighlight] = useState<{ originId: string; hops: Record<string, number> } | null>(null);

  const [assets, setAssets] = useState<GeoFeature[]>([]);
  const [stations, setStations] = useState<StationInfo[]>([]);
  const [openIssues, setOpenIssues] = useState<IssueReport[]>([]);
  const [simStatus, setSimStatus] = useState({ enabled: true, interval_seconds: 4, packets_sent: 0 });
  const [alerts, setAlerts] = useState<LiveAlert[]>([]);
  const [dataVersion, setDataVersion] = useState(0);

  const refreshMapData = useCallback(async () => {
    try {
      const [aRes, sRes, iRes, simRes] = await Promise.all([
        api.getAssets(),
        api.getStations(),
        api.getIssues('open'),
        api.getSimulatorStatus(),
      ]);
      setAssets(aRes.features);
      setStations(sRes.stations);
      setOpenIssues(iRes.issues);
      setSimStatus({
        enabled: simRes.enabled,
        interval_seconds: simRes.interval_seconds,
        packets_sent: simRes.packets_sent,
      });
      setDataVersion((v) => v + 1);
    } catch {
      // ignore transient network errors
    }
  }, []);

  useEffect(() => {
    refreshMapData();
    const timer = setInterval(async () => {
      try {
        const [simRes, sRes] = await Promise.all([api.getSimulatorStatus(), api.getStations()]);
        setSimStatus({
          enabled: simRes.enabled,
          interval_seconds: simRes.interval_seconds,
          packets_sent: simRes.packets_sent,
        });
        setStations(sRes.stations);
      } catch {
        // ignore transient poll errors
      }
    }, 4500);
    return () => clearInterval(timer);
  }, [refreshMapData]);

  useEffect(() => {
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${proto}//${window.location.host}/ws/alerts`;
    let ws: WebSocket | null = null;
    let alive = true;

    const connect = () => {
      if (!alive) return;
      ws = new WebSocket(wsUrl);
      ws.onmessage = (evt) => {
        try {
          const alert: LiveAlert = JSON.parse(evt.data);
          setAlerts((prev) => [alert, ...prev.filter((a) => a.id !== alert.id)].slice(0, 2));
          refreshMapData();
        } catch {
          // ignore malformed frames
        }
      };
      ws.onclose = () => {
        if (alive) setTimeout(connect, 3000);
      };
    };
    connect();
    return () => {
      alive = false;
      ws?.close();
    };
  }, [refreshMapData]);

  const dismissAlert = useCallback((id: string) => {
    setAlerts((prev) => prev.filter((a) => a.id !== id));
  }, []);

  return (
    <AppContext.Provider
      value={{
        corridor,
        setCorridor,
        activeLens,
        setActiveLens,
        xrayMode,
        setXrayMode,
        dropPinMode,
        setDropPinMode,
        pendingDropCoords,
        setPendingDropCoords,
        selectedEntity,
        setSelectedEntity,
        highlightRadius,
        setHighlightRadius,
        cascadeHighlight,
        setCascadeHighlight,
        assets,
        stations,
        openIssues,
        simStatus,
        alerts,
        dismissAlert,
        refreshMapData,
        dataVersion,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useApp must be used inside AppProvider');
  return ctx;
}
