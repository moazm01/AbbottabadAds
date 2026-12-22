import React, { useEffect, useState } from 'react';
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { ChevronDown, ChevronRight, CloudRain, Code2, Gauge, RotateCcw, Send, Sun, Zap } from 'lucide-react';
import { api, QueryEnvelope } from '../api/client';
import { useApp } from '../context/AppContext';

const SAMPLE_VALID_JSON = `{
  "title": "Blocked Culvert near Fawara Chowk",
  "category": "blocked_drain",
  "severity": 4,
  "location": { "type": "Point", "coordinates": [73.2139, 34.1419] },
  "corridor": "Supply Bazaar",
  "status": "open"
}`;

export const ControlRoomLens: React.FC = () => {
  const { stations, refreshMapData, dataVersion } = useApp();
  const [feedback, setFeedback] = useState<{ ok: boolean; msg: string } | null>(null);
  const [jsonText, setJsonText] = useState(SAMPLE_VALID_JSON);
  const [showSensorBox, setShowSensorBox] = useState(false);

  const [stationId, setStationId] = useState('stn_supply_dhq');
  const [pm25, setPm25] = useState(165);
  const [coPpm, setCoPpm] = useState(4.2);
  const [vehicles, setVehicles] = useState(145);
  const [rain, setRain] = useState(0);

  const [q9, setQ9] = useState<QueryEnvelope<any> | null>(null);
  const [q10, setQ10] = useState<QueryEnvelope<any> | null>(null);

  const loadAudits = () => {
    api.runQuery('q09', { explain: true }).then(setQ9).catch(() => {});
    api.runQuery('q10', { explain: true }).then(setQ10).catch(() => {});
  };

  useEffect(() => {
    loadAudits();
  }, [dataVersion]);

  const sendRawJson = async (makeInvalid = false) => {
    setFeedback(null);
    try {
      const parsed = JSON.parse(jsonText);
      if (makeInvalid) parsed.severity = 99;
      await api.rawInsert('issue_reports', parsed);
      setFeedback({ ok: true, msg: 'Accepted: document passed MongoDB $jsonSchema validation.' });
      await refreshMapData();
    } catch (e: any) {
      setFeedback({ ok: false, msg: e.message });
    }
  };

  const sendManualReading = async () => {
    setFeedback(null);
    try {
      const res = await api.injectReading({
        station_id: stationId,
        pm25,
        co_ppm: coPpm,
        vehicle_count: vehicles,
        avg_speed_kmh: Math.max(8, Math.round(52 - vehicles * 0.25)),
        rainfall_mm: rain,
      });
      setFeedback({
        ok: true,
        msg: `Saved to Time-Series collection. ${res.alert_triggered ? 'High PM2.5 alert broadcast.' : ''}`,
      });
      await refreshMapData();
    } catch (e: any) {
      setFeedback({ ok: false, msg: e.message });
    }
  };

  const runScenario = async (name: 'monsoon_flood' | 'school_rush') => {
    setFeedback(null);
    try {
      const res = await api.triggerScenario(name);
      setFeedback({ ok: true, msg: res.message });
      await refreshMapData();
    } catch (e: any) {
      setFeedback({ ok: false, msg: e.message });
    }
  };

  const resetAll = async () => {
    const res = await api.resetDemo();
    setFeedback({ ok: true, msg: res.message });
    await refreshMapData();
  };

  return (
    <div className="space-y-3.5 text-xs">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h2 className="text-lg font-extrabold tracking-tight text-[#141816]">
            Benchmarks &amp; Validation
          </h2>
          <p className="text-[11px] text-[#48504B] mt-0.5 leading-relaxed">
            Prove index speedup, test strict <code>$jsonSchema</code> rejection, and audit data sources.
          </p>
        </div>
        <button
          type="button"
          onClick={resetAll}
          title="Reset manual demo records"
          className="tactile-press rounded-lg bg-[#EAE4D7] px-2.5 py-1.5 text-[10px] font-bold text-[#141816] flex items-center gap-1 shrink-0"
        >
          <RotateCcw className="h-3 w-3" /> Reset
        </button>
      </div>

      {feedback && (
        <div
          role="status"
          className={`rounded-xl p-2.5 text-[11px] font-semibold shadow-beautiful-sm ${
            feedback.ok ? 'bg-[#E5F2EE] text-[#094439]' : 'bg-[#FDECE8] text-[#D93814]'
          }`}
        >
          {feedback.msg}
        </div>
      )}

      {/* 1. Index Benchmark (COLLSCAN vs IXSCAN) */}
      {q10 && (
        <div className="rounded-xl bg-white p-3 space-y-2 shadow-beautiful-sm">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-1.5 font-extrabold text-[#141816]">
              <Gauge className="h-4 w-4 text-[#0D5C4D]" aria-hidden="true" />
              <span>Index Benchmark (COLLSCAN vs. IXSCAN)</span>
            </div>
            <button
              type="button"
              onClick={loadAudits}
              className="tactile-press rounded-lg bg-[#EAE4D7] px-2 py-1 text-[10px] font-bold flex items-center gap-1"
            >
              <Zap className="h-3 w-3 text-[#0D5C4D]" aria-hidden="true" /> Re-Run
            </button>
          </div>
          <div className="h-32 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={q10.data}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5E0D5" />
                <XAxis dataKey="collection" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 10 }} width={32} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 10 }} />
                <Bar dataKey="collscan_docs" fill="#D93814" name="Full Scan" radius={[4, 4, 0, 0]} />
                <Bar dataKey="ixscan_docs" fill="#0D5C4D" name="Indexed" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          {q10.data.map((b, i) => (
            <div key={i} className="rounded-lg bg-[#F3EFE6] px-2.5 py-1.5 flex justify-between font-mono-tabular text-[10px]">
              <span className="font-sans font-semibold">{b.collection}</span>
              <span className="font-bold text-[#0D5C4D]">{b.docs_reduction_ratio}× fewer docs scanned</span>
            </div>
          ))}
        </div>
      )}

      {/* 2. $jsonSchema Validation Gate */}
      <div className="rounded-xl bg-white p-3 space-y-2 shadow-beautiful-sm">
        <div className="flex items-center gap-1.5 font-extrabold text-[#141816]">
          <Code2 className="h-4 w-4 text-[#0D5C4D]" aria-hidden="true" />
          <span>Strict $jsonSchema Validation Test</span>
        </div>
        <textarea
          aria-label="Test JSON document"
          rows={5}
          value={jsonText}
          onChange={(e) => setJsonText(e.target.value)}
          className="w-full rounded-lg bg-[#141816] p-2 font-mono-tabular text-[10px] text-emerald-100"
        />
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => sendRawJson(false)}
            className="tactile-press flex-1 rounded-lg bg-[#0D5C4D] py-2 text-[11px] font-bold text-white"
          >
            Insert Valid JSON
          </button>
          <button
            type="button"
            onClick={() => sendRawJson(true)}
            className="tactile-press flex-1 rounded-lg bg-[#FDECE8] py-2 text-[11px] font-bold text-[#D93814]"
          >
            Test Invalid (severity=99)
          </button>
        </div>
      </div>

      {/* 3. Data Provenance Audit ($unionWith) */}
      {q9 && (
        <div className="rounded-xl bg-white p-3 space-y-2 shadow-beautiful-sm">
          <div className="font-extrabold text-[#141816]">Data Provenance Audit ($unionWith)</div>
          <div className="space-y-1.5">
            {q9.data.map((src) => (
              <div key={src.source_id} className="flex items-center justify-between text-[11px]">
                <div>
                  <div className="font-semibold text-[#141816]">{src.name}</div>
                  <div className="font-mono-tabular text-[9.5px] text-[#707873]">{src.type}</div>
                </div>
                <div className="font-mono-tabular text-right">
                  <div className="font-bold">{src.total_docs.toLocaleString()}</div>
                  <div className="text-[9.5px] text-[#0D5C4D]">{src.percentage}%</div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 4. Collapsible Manual Sensor Injection */}
      <div className="rounded-xl bg-white p-3 shadow-beautiful-sm">
        <button
          type="button"
          onClick={() => setShowSensorBox((s) => !s)}
          aria-expanded={showSensorBox}
          className="w-full flex items-center justify-between font-bold text-[#141816]"
        >
          <span className="flex items-center gap-1.5">
            {showSensorBox ? <ChevronDown className="h-3.5 w-3.5 text-[#0D5C4D]" /> : <ChevronRight className="h-3.5 w-3.5 text-[#707873]" />}
            <span>Manual Virtual Sensor Injection</span>
          </span>
          <span className="text-[10px] text-[#707873]">{showSensorBox ? 'Hide' : 'Open'}</span>
        </button>

        {showSensorBox && (
          <div className="mt-2.5 space-y-2.5">
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => runScenario('monsoon_flood')}
                className="tactile-press flex items-center justify-center gap-1 rounded-lg bg-[#0D5C4D] py-1.5 text-[10.5px] font-bold text-white"
              >
                <CloudRain className="h-3.5 w-3.5" /> Monsoon Storm
              </button>
              <button
                type="button"
                onClick={() => runScenario('school_rush')}
                className="tactile-press flex items-center justify-center gap-1 rounded-lg bg-[#D93814] py-1.5 text-[10.5px] font-bold text-white"
              >
                <Sun className="h-3.5 w-3.5" /> School Rush
              </button>
            </div>
            <select
              aria-label="Choose monitoring station"
              value={stationId}
              onChange={(e) => setStationId(e.target.value)}
              className="w-full rounded-lg border border-black/15 bg-[#FCFBF7] px-2.5 py-1.5 font-semibold"
            >
              {stations.map((s) => (
                <option key={s.station_id} value={s.station_id}>
                  {s.name} ({s.corridor})
                </option>
              ))}
            </select>
            <div>
              <div className="flex justify-between text-[11px]">
                <span>PM2.5 Dust</span>
                <b className="font-mono-tabular text-[#D93814]">{pm25} µg/m³</b>
              </div>
              <input type="range" min={10} max={280} value={pm25} onChange={(e) => setPm25(Number(e.target.value))} className="w-full" />
            </div>
            <div>
              <div className="flex justify-between text-[11px]">
                <span>Vehicles</span>
                <b className="font-mono-tabular text-[#0D5C4D]">{vehicles} cars</b>
              </div>
              <input type="range" min={10} max={220} value={vehicles} onChange={(e) => setVehicles(Number(e.target.value))} className="w-full" />
            </div>
            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <div className="flex justify-between text-[10.5px]">
                  <span>CO</span>
                  <b className="font-mono-tabular">{coPpm} ppm</b>
                </div>
                <input type="range" min={0.5} max={12} step={0.5} value={coPpm} onChange={(e) => setCoPpm(Number(e.target.value))} className="w-full" />
              </div>
              <div>
                <div className="flex justify-between text-[10.5px]">
                  <span>Rainfall</span>
                  <b className="font-mono-tabular">{rain} mm/h</b>
                </div>
                <input type="range" min={0} max={60} step={2} value={rain} onChange={(e) => setRain(Number(e.target.value))} className="w-full" />
              </div>
            </div>
            <button
              type="button"
              onClick={sendManualReading}
              className="tactile-press flex w-full items-center justify-center gap-1.5 rounded-lg bg-[#141816] py-2 text-[11px] font-bold text-[#FCFBF7]"
            >
              <Send className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Insert Reading into Time-Series</span>
            </button>
          </div>
        )}
      </div>
    </div>
  );
};
