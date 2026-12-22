import React, { useEffect, useState } from 'react';
import { CheckCircle2, GitFork, RotateCcw, ShieldCheck } from 'lucide-react';
import { api, QueryEnvelope } from '../api/client';
import { useApp } from '../context/AppContext';

export const FixFirstLens: React.FC = () => {
  const { assets, corridor, setHighlightRadius, setCascadeHighlight, refreshMapData, dataVersion } = useApp();
  const [mode, setMode] = useState<'acid' | 'cascade'>('acid');
  const [radiusM, setRadiusM] = useState(500);
  const [selectedRoadId, setSelectedRoadId] = useState('road_supply_main');
  const [q1, setQ1] = useState<QueryEnvelope<any> | null>(null);
  const [q4, setQ4] = useState<QueryEnvelope<any> | null>(null);
  const [q13, setQ13] = useState<QueryEnvelope<any> | null>(null);
  const [loading, setLoading] = useState(true);
  const [statusBanner, setStatusBanner] = useState<string | null>(null);

  const roads = assets.filter((a) => a.properties.category === 'road');

  useEffect(() => {
    setLoading(true);
    api
      .runQuery('q01', { radius_m: radiusM, corridor, explain: true })
      .then(setQ1)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [radiusM, corridor, dataVersion]);

  useEffect(() => {
    if (mode !== 'cascade') {
      setCascadeHighlight(null);
      return;
    }
    api
      .runQuery('q04', { road_id: selectedRoadId, explain: true })
      .then((res) => {
        setQ4(res);
        const hops: Record<string, number> = {};
        res.data.forEach((d: any) => {
          if (d.downstream_id) hops[d.downstream_id] = d.hop;
        });
        setCascadeHighlight({ originId: selectedRoadId, hops });
      })
      .catch(() => {});
    api.runQuery('q13', { explain: true }).then(setQ13).catch(() => {});
  }, [mode, selectedRoadId, setCascadeHighlight, dataVersion]);

  const handleResolve = async (reportId: string, simulateFailure = false) => {
    setStatusBanner(null);
    const res = await api.resolveIssue(reportId, simulateFailure);
    if (res.rolled_back) {
      setStatusBanner(
        `ACID Rollback Verified — simulated crash aborted; ${reportId} stayed "${res.issue_status_after_rollback}" and road stayed unchanged.`
      );
    } else {
      setStatusBanner(
        `ACID Commit Saved — resolved ${reportId}${res.linked_road_reopened ? ` & reopened ${res.linked_road_reopened}` : ''}.`
      );
    }
    await refreshMapData();
  };

  return (
    <div className="space-y-3.5 text-xs">
      <div>
        <h2 className="text-lg font-extrabold tracking-tight text-[#141816]">
          ACID &amp; Spatial Map
        </h2>
        <p className="text-[11px] text-[#48504B] mt-0.5 leading-relaxed">
          Test atomic commits/rollbacks, highlight 3-hop road cascades on the map, or click any road for its 75m spatial scan.
        </p>
      </div>

      {/* Simple 2-Mode Switch */}
      <div className="grid grid-cols-2 gap-1 rounded-xl bg-[#EAE4D7] p-1">
        <button
          type="button"
          onClick={() => setMode('acid')}
          className={`rounded-lg py-1.5 text-[11px] font-bold transition-colors ${
            mode === 'acid' ? 'bg-white text-[#141816] shadow-beautiful-sm' : 'text-[#48504B]'
          }`}
        >
          Hospital Triage &amp; ACID
        </button>
        <button
          type="button"
          onClick={() => setMode('cascade')}
          className={`rounded-lg py-1.5 text-[11px] font-bold transition-colors ${
            mode === 'cascade' ? 'bg-white text-[#141816] shadow-beautiful-sm' : 'text-[#48504B]'
          }`}
        >
          Road Cascade ($graphLookup)
        </button>
      </div>

      {statusBanner && (
        <div
          role="status"
          className="rounded-xl bg-[#E5F2EE] p-3 text-[11px] font-semibold text-[#094439] flex items-start gap-2 shadow-beautiful-sm"
        >
          <ShieldCheck className="h-4 w-4 shrink-0 text-[#0D5C4D] mt-0.5" aria-hidden="true" />
          <span>{statusBanner}</span>
        </div>
      )}

      {mode === 'acid' && (
        <>
          <div className="rounded-xl bg-white p-3 shadow-beautiful-sm">
            <div className="flex items-center justify-between font-semibold">
              <label htmlFor="radius-slider" className="text-[#48504B]">
                Search radius around hospitals &amp; schools
              </label>
              <span className="font-mono-tabular text-[#0D5C4D] font-bold">{radiusM} m</span>
            </div>
            <input
              id="radius-slider"
              type="range"
              min={150}
              max={1200}
              step={50}
              value={radiusM}
              onChange={(e) => setRadiusM(Number(e.target.value))}
              className="mt-2 w-full cursor-pointer"
            />
          </div>

          {loading && !q1 ? (
            <div className="space-y-2">
              {[0, 1, 2].map((i) => (
                <div key={i} className="h-20 rounded-xl bg-[#EAE4D7]/60 animate-pulse" />
              ))}
            </div>
          ) : (
            <div className="space-y-2">
              {q1?.data.map((item) => (
                <div
                  key={`${item.report_id}_${item.facility_id}`}
                  onMouseEnter={() => setHighlightRadius({ coords: item.facility_coords, radiusM })}
                  onMouseLeave={() => setHighlightRadius(null)}
                  className="rounded-xl bg-white p-3 shadow-beautiful-sm border-l-[3px] border-l-[#0D5C4D]"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <span className="rounded bg-[#E5F2EE] px-1.5 py-0.5 text-[10px] font-bold text-[#0D5C4D]">
                        {item.distance_m}m from {item.facility_name}
                      </span>
                      <div className="mt-1.5 font-bold text-[12.5px] text-[#141816] leading-snug">
                        {item.title}
                      </div>
                      <div className="mt-0.5 text-[10.5px] text-[#707873]">
                        {item.corridor} · Severity {item.severity}/5 · Open {item.hours_open}h
                      </div>
                    </div>
                    <div className="font-mono-tabular text-sm font-extrabold text-[#D93814] shrink-0">
                      {item.urgency_score}
                    </div>
                  </div>

                  <div className="mt-2.5 flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => handleResolve(item.report_id, false)}
                      className="tactile-press flex-1 flex items-center justify-center gap-1 rounded-lg bg-[#0D5C4D] py-1.5 text-[11px] font-bold text-white hover:bg-[#094439]"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Resolve (ACID)</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleResolve(item.report_id, true)}
                      className="tactile-press flex items-center gap-1 rounded-lg bg-[#FDECE8] px-2.5 py-1.5 text-[11px] font-bold text-[#D93814] hover:bg-orange-100"
                    >
                      <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Test Rollback</span>
                    </button>
                  </div>
                </div>
              ))}
              {q1 && q1.data.length === 0 && (
                <div className="rounded-xl bg-white p-5 text-center text-[#707873] shadow-beautiful-sm">
                  No open issues within {radiusM}m. Widen the slider above.
                </div>
              )}
            </div>
          )}
        </>
      )}

      {mode === 'cascade' && (
        <div className="space-y-3">
          <div className="rounded-xl bg-white p-3 shadow-beautiful-sm">
            <label htmlFor="domino-road-select" className="font-bold block mb-1.5 text-[11px] text-[#48504B]">
              Starting Road (highlights 1–3 hops on map)
            </label>
            <select
              id="domino-road-select"
              value={selectedRoadId}
              onChange={(e) => setSelectedRoadId(e.target.value)}
              className="w-full rounded-lg border border-black/15 bg-[#FCFBF7] px-2.5 py-1.5 text-xs font-semibold"
            >
              {roads.map((r) => (
                <option key={r.properties.asset_id} value={r.properties.asset_id}>
                  {r.properties.name}
                </option>
              ))}
            </select>
          </div>

          {q4 && (
            <div className="space-y-1.5">
              <div className="flex items-center justify-between rounded-xl bg-[#FDECE8] px-3 py-2 text-[11px]">
                <span className="flex items-center gap-1.5 font-bold text-[#141816]">
                  <GitFork className="h-3.5 w-3.5 text-[#D93814]" /> Downstream Roads
                </span>
                <span className="font-mono-tabular font-extrabold text-[#D93814]">
                  {q4.summary.affected_roads} affected
                </span>
              </div>
              {q4.data.slice(0, 8).map((d) => (
                <div
                  key={`${d.downstream_id}_${d.hop}`}
                  className="rounded-xl bg-white px-3 py-2 flex items-center justify-between shadow-beautiful-sm"
                >
                  <div className="min-w-0">
                    <span className="font-mono-tabular rounded bg-[#D93814] px-1.5 py-0.5 text-[9.5px] font-bold text-white mr-1.5">
                      +{d.hop}
                    </span>
                    <span className="font-bold text-[#141816]">{d.downstream_name}</span>
                  </div>
                  <span className="font-mono-tabular text-[9.5px] uppercase text-[#707873]">
                    {d.downstream_status}
                  </span>
                </div>
              ))}
            </div>
          )}

          {q13 && (
            <div className="space-y-1.5 pt-2 border-t border-black/10">
              <div className="font-bold text-[#141816]">Hospital Ambulance Access Scores</div>
              {q13.data.map((h) => (
                <div key={h.hospital_id} className="rounded-xl bg-white px-3 py-2 flex items-center justify-between shadow-beautiful-sm">
                  <div>
                    <div className="font-bold text-[#141816]">{h.hospital_name}</div>
                    <div className="text-[10px] text-[#707873]">
                      {h.blocked_count} blocked · {h.congested_count} slow of {h.total_approach_roads} roads
                    </div>
                  </div>
                  <span className="font-mono-tabular font-extrabold text-sm text-[#0D5C4D]">
                    {h.safety_score}/100
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
