import React, { useEffect, useState } from 'react';
import { Check, Copy, Database, Play, Zap } from 'lucide-react';
import { api, QueryEnvelope, QueryMeta } from '../api/client';

export const QueryWorkbenchLens: React.FC = () => {
  const [catalog, setCatalog] = useState<QueryMeta[]>([]);
  const [selectedQid, setSelectedQid] = useState<string>('q01');
  const [result, setResult] = useState<QueryEnvelope<any> | null>(null);
  const [loading, setLoading] = useState(false);
  const [copied, setCopied] = useState(false);

  const [radiusM, setRadiusM] = useState(500);
  const [roadId, setRoadId] = useState('road_supply_main');
  const [shiftHours, setShiftHours] = useState(8);
  const [days, setDays] = useState(7);

  useEffect(() => {
    api
      .getQueryCatalog()
      .then((res) => setCatalog(res.queries))
      .catch(() => {});
  }, []);

  const executeSelected = async (qid = selectedQid) => {
    setLoading(true);
    try {
      const params: Record<string, string | number | boolean> = { explain: true };
      if (qid === 'q01') params.radius_m = radiusM;
      if (qid === 'q04' || qid === 'q07') params.road_id = roadId;
      if (qid === 'q11') params.shift_hours = shiftHours;
      if (qid === 'q03' || qid === 'q08' || qid === 'q15') params.days = days;
      const res = await api.runQuery(qid, params);
      setResult(res);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    executeSelected(selectedQid);
  }, [selectedQid]);

  const copyPipeline = () => {
    if (!result) return;
    navigator.clipboard.writeText(JSON.stringify(result.pipeline, null, 2));
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div className="fixed top-20 bottom-22 left-3.5 right-3.5 z-[960] flex justify-center pointer-events-none">
      <div className="pointer-events-auto w-full max-w-6xl h-full rounded-[22px] bg-[#F3EFE6]/98 backdrop-blur-md shadow-beautiful-lg border border-black/10 flex overflow-hidden">
        {/* Left Sidebar: 15 Named Queries */}
        <div className="w-64 shrink-0 border-r border-black/10 bg-[#FCFBF7] swiss-scroll overflow-y-auto p-3 space-y-1">
          <div className="px-2 py-1.5 font-mono-tabular text-[10px] font-bold uppercase tracking-wider text-[#707873]">
            MongoDB 7.0 Queries (15)
          </div>
          {catalog.map((item) => {
            const active = selectedQid === item.query_id;
            return (
              <button
                key={item.query_id}
                type="button"
                onClick={() => setSelectedQid(item.query_id)}
                className={`w-full text-left rounded-xl px-2.5 py-2 tactile-press transition-colors ${
                  active
                    ? 'bg-[#0D5C4D] text-[#FCFBF7]'
                    : 'text-[#141816] hover:bg-[#EAE4D7]/60'
                }`}
              >
                <div className="text-[11.5px] font-bold leading-snug">{item.title}</div>
                <div
                  className={`mt-0.5 font-mono-tabular text-[9.5px] truncate ${
                    active ? 'text-emerald-200' : 'text-[#707873]'
                  }`}
                >
                  {item.operators.slice(0, 3).join(' · ')}
                </div>
              </button>
            );
          })}
        </div>

        {/* Right Side: Description + Parameters + Side-by-Side Pipeline & Live Output */}
        <div className="flex-1 flex flex-col overflow-hidden p-4 gap-3 text-xs">
          {result && (
            <div className="rounded-2xl bg-white p-3.5 shadow-beautiful-sm flex flex-wrap items-center justify-between gap-3">
              <div className="min-w-0 flex-1">
                <div className="font-extrabold text-sm text-[#141816]">{result.meta.title}</div>
                <p className="mt-0.5 text-[11.5px] text-[#48504B] leading-snug">
                  {result.meta.kid_explanation}
                </p>
                <div className="mt-1.5 flex flex-wrap gap-1">
                  {result.meta.collections.map((c) => (
                    <span
                      key={c}
                      className="rounded bg-[#EAE4D7] px-1.5 py-0.5 font-mono-tabular text-[9.5px] font-semibold text-[#141816]"
                    >
                      {c}
                    </span>
                  ))}
                  {result.meta.operators.map((op) => (
                    <span
                      key={op}
                      className="rounded bg-[#E5F2EE] px-1.5 py-0.5 font-mono-tabular text-[9.5px] font-semibold text-[#0D5C4D]"
                    >
                      {op}
                    </span>
                  ))}
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2 shrink-0">
                {selectedQid === 'q01' && (
                  <label className="flex items-center gap-1.5 rounded-xl bg-[#F3EFE6] px-2.5 py-1.5 font-mono-tabular text-[11px]">
                    <span>radius_m:</span>
                    <input
                      type="number"
                      min={100}
                      max={1500}
                      step={50}
                      value={radiusM}
                      onChange={(e) => setRadiusM(Number(e.target.value))}
                      className="w-16 rounded bg-white px-1.5 py-0.5 font-bold"
                    />
                  </label>
                )}
                {(selectedQid === 'q04' || selectedQid === 'q07') && (
                  <select
                    value={roadId}
                    onChange={(e) => setRoadId(e.target.value)}
                    className="rounded-xl bg-[#F3EFE6] px-2.5 py-1.5 font-mono-tabular text-[11px] font-bold"
                  >
                    <option value="road_supply_main">road_supply_main</option>
                    <option value="road_fawara_link">road_fawara_link</option>
                    <option value="road_mansehra_mid">road_mansehra_mid</option>
                    <option value="road_mandian_south">road_mandian_south</option>
                    <option value="road_kakul_south">road_kakul_south</option>
                  </select>
                )}
                {selectedQid === 'q11' && (
                  <label className="flex items-center gap-1.5 rounded-xl bg-[#F3EFE6] px-2.5 py-1.5 font-mono-tabular text-[11px]">
                    <span>shift_hours:</span>
                    <input
                      type="number"
                      min={2}
                      max={16}
                      value={shiftHours}
                      onChange={(e) => setShiftHours(Number(e.target.value))}
                      className="w-14 rounded bg-white px-1.5 py-0.5 font-bold"
                    />
                  </label>
                )}
                {(selectedQid === 'q03' || selectedQid === 'q08' || selectedQid === 'q15') && (
                  <label className="flex items-center gap-1.5 rounded-xl bg-[#F3EFE6] px-2.5 py-1.5 font-mono-tabular text-[11px]">
                    <span>days:</span>
                    <input
                      type="number"
                      min={1}
                      max={30}
                      value={days}
                      onChange={(e) => setDays(Number(e.target.value))}
                      className="w-14 rounded bg-white px-1.5 py-0.5 font-bold"
                    />
                  </label>
                )}

                <button
                  type="button"
                  onClick={() => executeSelected(selectedQid)}
                  className="tactile-press flex items-center gap-1.5 rounded-xl bg-[#0D5C4D] px-3.5 py-2 text-[11px] font-bold text-white shadow-beautiful-sm hover:bg-[#094439]"
                >
                  <Play className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{loading ? 'Running...' : 'Run Query'}</span>
                </button>
              </div>
            </div>
          )}

          {/* Side-by-Side Split */}
          <div className="flex-1 grid grid-cols-1 lg:grid-cols-2 gap-3 min-h-0">
            <div className="rounded-2xl bg-[#141816] text-stone-100 flex flex-col overflow-hidden shadow-beautiful-md">
              <div className="px-3.5 py-2.5 border-b border-white/10 flex items-center justify-between">
                <span className="flex items-center gap-1.5 font-mono-tabular text-[10px] font-bold uppercase tracking-wider text-emerald-300">
                  <Database className="h-3.5 w-3.5" />
                  Aggregation Pipeline
                </span>
                <button
                  type="button"
                  onClick={copyPipeline}
                  className="tactile-press flex items-center gap-1 rounded-lg bg-white/10 px-2 py-0.5 text-[10px] font-semibold hover:bg-white/20"
                >
                  {copied ? <Check className="h-3 w-3 text-emerald-300" /> : <Copy className="h-3 w-3" />}
                  <span>{copied ? 'Copied' : 'Copy'}</span>
                </button>
              </div>
              <pre className="swiss-scroll flex-1 overflow-auto p-3.5 font-mono-tabular text-[10.5px] leading-relaxed text-emerald-100">
                {result ? JSON.stringify(result.pipeline, null, 2) : 'Loading pipeline...'}
              </pre>
            </div>

            <div className="rounded-2xl bg-white flex flex-col overflow-hidden shadow-beautiful-sm">
              <div className="px-3.5 py-2.5 border-b border-black/10 flex flex-wrap items-center justify-between gap-2 bg-[#FCFBF7]">
                <span className="font-bold text-[#141816]">
                  Live Output ({result?.count ?? 0} docs)
                </span>
                {result?.explain_stats && (
                  <div className="flex items-center gap-1.5 font-mono-tabular text-[10px]">
                    <span
                      className={`rounded-md px-1.5 py-0.5 font-bold ${
                        result.explain_stats.scan_type === 'IXSCAN'
                          ? 'bg-[#E5F2EE] text-[#0D5C4D]'
                          : 'bg-[#FDECE8] text-[#D93814]'
                      }`}
                    >
                      {result.explain_stats.scan_type}
                    </span>
                    <span className="rounded-md bg-[#EAE4D7] px-1.5 py-0.5">
                      {result.explain_stats.docs_examined} docs
                    </span>
                    <span className="rounded-md bg-[#EAE4D7] px-1.5 py-0.5">
                      {result.explain_stats.keys_examined} keys
                    </span>
                    <span className="rounded-md bg-[#EAE4D7] px-1.5 py-0.5 flex items-center gap-0.5">
                      <Zap className="h-2.5 w-2.5 text-[#0D5C4D]" />
                      {result.explain_stats.execution_time_ms}ms
                    </span>
                  </div>
                )}
              </div>
              <pre className="swiss-scroll flex-1 overflow-auto p-3.5 font-mono-tabular text-[10.5px] leading-relaxed text-[#141816] bg-[#FCFBF7]/40">
                {result ? JSON.stringify(result.data.slice(0, 12), null, 2) : 'Executing query...'}
              </pre>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
