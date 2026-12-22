import React, { useEffect, useState } from 'react';
import { ChevronDown, ChevronRight, KeyRound, Layers, ShieldCheck } from 'lucide-react';
import { api, DbOverview } from '../api/client';
import { useApp } from '../context/AppContext';

export const SchemaEngineLens: React.FC = () => {
  const { dataVersion } = useApp();
  const [overview, setOverview] = useState<DbOverview | null>(null);
  const [expanded, setExpanded] = useState<string | null>('issue_reports');

  useEffect(() => {
    api.getDbOverview().then(setOverview).catch(() => {});
  }, [dataVersion]);

  const formatKeys = (keys: Record<string, any>) =>
    Object.entries(keys)
      .map(([k, v]) => `${k}: ${v}`)
      .join(', ');

  return (
    <div className="space-y-3.5 text-xs">
      <div>
        <h2 className="text-lg font-extrabold tracking-tight text-[#141816]">
          Schema &amp; Indexes
        </h2>
        <p className="text-[11px] text-[#48504B] mt-0.5 leading-relaxed">
          Live collections, Time-Series buckets, strict <code>$jsonSchema</code> rules, and indexes in <code>abbottabad_ads</code>.
        </p>
      </div>

      {/* Compact Cluster Summary */}
      <div className="grid grid-cols-3 gap-2 font-mono-tabular">
        <div className="rounded-xl bg-[#141816] p-2.5 text-[#FCFBF7]">
          <div className="text-[9px] uppercase text-stone-400">Collections</div>
          <div className="text-base font-extrabold text-emerald-300">{overview?.total_collections ?? 8}</div>
        </div>
        <div className="rounded-xl bg-white p-2.5 shadow-beautiful-sm">
          <div className="text-[9px] uppercase text-[#707873]">Documents</div>
          <div className="text-base font-extrabold text-[#141816]">
            {overview ? overview.total_documents.toLocaleString() : '—'}
          </div>
        </div>
        <div className="rounded-xl bg-white p-2.5 shadow-beautiful-sm">
          <div className="text-[9px] uppercase text-[#707873]">Replica Set</div>
          <div className="text-base font-extrabold text-[#0D5C4D]">rs0</div>
        </div>
      </div>

      {/* Collections List */}
      <div className="space-y-1.5">
        {!overview ? (
          <div className="space-y-2">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="h-12 rounded-xl bg-[#EAE4D7]/60 animate-pulse" />
            ))}
          </div>
        ) : (
          overview.collections.map((c) => {
            const isOpen = expanded === c.name;
            const isTs = c.type === 'timeseries';
            return (
              <div
                key={c.name}
                className="rounded-xl bg-white shadow-beautiful-sm overflow-hidden border border-black/[0.05]"
              >
                <button
                  type="button"
                  onClick={() => setExpanded(isOpen ? null : c.name)}
                  aria-expanded={isOpen}
                  className="w-full p-2.5 text-left flex items-center justify-between gap-2 hover:bg-[#FCFBF7]"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      {isOpen ? (
                        <ChevronDown className="h-3.5 w-3.5 text-[#0D5C4D] shrink-0" />
                      ) : (
                        <ChevronRight className="h-3.5 w-3.5 text-[#707873] shrink-0" />
                      )}
                      <span className="font-mono-tabular font-bold text-[11.5px] text-[#141816] truncate">
                        {c.name}
                      </span>
                    </div>
                    <div className="mt-1 ml-5 flex flex-wrap items-center gap-1">
                      {isTs ? (
                        <span className="rounded bg-[#E5F2EE] px-1.5 py-0.5 font-mono-tabular text-[9px] font-bold text-[#0D5C4D]">
                          TIME-SERIES
                        </span>
                      ) : c.validation_level ? (
                        <span className="rounded bg-[#EAE4D7] px-1.5 py-0.5 font-mono-tabular text-[9px] font-bold text-[#141816]">
                          $jsonSchema
                        </span>
                      ) : null}
                      <span className="font-mono-tabular text-[9px] text-[#707873]">
                        {c.indexes.length} indexes
                      </span>
                    </div>
                  </div>
                  <div className="text-right font-mono-tabular shrink-0 text-[11px] font-bold text-[#141816]">
                    {c.count.toLocaleString()}
                  </div>
                </button>

                {isOpen && (
                  <div className="border-t border-black/[0.06] bg-[#FCFBF7] px-3 py-2.5 space-y-2 text-[11px]">
                    {c.timeseries && (
                      <div className="flex items-center gap-1.5 font-mono-tabular text-[10px] text-[#0D5C4D]">
                        <Layers className="h-3 w-3 shrink-0" />
                        <span>
                          timeField: <b>{c.timeseries.timeField}</b> · metaField: <b>{c.timeseries.metaField}</b>
                        </span>
                      </div>
                    )}

                    {c.required_fields.length > 0 && (
                      <div>
                        <div className="flex items-center gap-1 font-mono-tabular text-[9px] font-bold uppercase text-[#707873] mb-1">
                          <ShieldCheck className="h-3 w-3 text-[#0D5C4D]" />
                          <span>Required Fields</span>
                        </div>
                        <div className="flex flex-wrap gap-1">
                          {c.required_fields.map((f) => (
                            <span
                              key={f}
                              className="rounded bg-[#EAE4D7]/80 px-1.5 py-0.5 font-mono-tabular text-[9.5px] text-[#141816]"
                            >
                              {f}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}

                    <div>
                      <div className="flex items-center gap-1 font-mono-tabular text-[9px] font-bold uppercase text-[#707873] mb-1">
                        <KeyRound className="h-3 w-3 text-[#0D5C4D]" />
                        <span>Indexes</span>
                      </div>
                      <div className="space-y-1">
                        {c.indexes.map((idx) => (
                          <div
                            key={idx.name}
                            className="rounded-lg bg-white border border-black/[0.06] px-2 py-1 font-mono-tabular text-[9.5px]"
                          >
                            <div className="flex items-center justify-between gap-1">
                              <span className="font-bold text-[#141816]">{idx.name}</span>
                              <div className="flex gap-1">
                                {idx.unique && <span className="rounded bg-[#141816] px-1 text-[8px] text-white">UNIQUE</span>}
                                {idx.sparse && <span className="rounded bg-amber-100 px-1 text-[8px] text-amber-800">SPARSE</span>}
                                {idx.partial && <span className="rounded bg-[#E5F2EE] px-1 text-[8px] text-[#0D5C4D]">PARTIAL</span>}
                              </div>
                            </div>
                            <div className="text-[#48504B] mt-0.5">{`{ ${formatKeys(idx.keys)} }`}</div>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};
