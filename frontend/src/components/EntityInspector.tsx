import React, { useEffect, useState } from 'react';
import { CheckCircle2, MapPin, ShieldAlert, X } from 'lucide-react';
import { AnimatePresence, motion } from 'motion/react';
import { api, QueryEnvelope } from '../api/client';
import { useApp } from '../context/AppContext';
import { XRayDrawer } from './XRayDrawer';

export const EntityInspector: React.FC = () => {
  const {
    selectedEntity,
    setSelectedEntity,
    pendingDropCoords,
    setPendingDropCoords,
    setDropPinMode,
    refreshMapData,
  } = useApp();

  const [q7Res, setQ7Res] = useState<QueryEnvelope<any> | null>(null);
  const [loadingQ7, setLoadingQ7] = useState(false);

  const [dropTitle, setDropTitle] = useState('New Blocked Drain on Road');
  const [dropCat, setDropCat] = useState<'blocked_drain' | 'pothole' | 'road_blockage' | 'streetlight'>('blocked_drain');
  const [dropSeverity, setDropSeverity] = useState(4);
  const [blockRoad, setBlockRoad] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setSelectedEntity(null);
        setPendingDropCoords(null);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [setSelectedEntity, setPendingDropCoords]);

  useEffect(() => {
    if (selectedEntity?.kind === 'road') {
      setLoadingQ7(true);
      api
        .runQuery('q07', { road_id: selectedEntity.id, explain: true })
        .then(setQ7Res)
        .catch(() => setQ7Res(null))
        .finally(() => setLoadingQ7(false));
    } else {
      setQ7Res(null);
    }
  }, [selectedEntity]);

  const submitDroppedIssue = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pendingDropCoords) return;
    setSubmitting(true);
    try {
      await api.createIssue({
        title: dropTitle,
        category: dropCat,
        severity: dropSeverity,
        lon: pendingDropCoords[0],
        lat: pendingDropCoords[1],
        block_linked_road: blockRoad,
      });
      setPendingDropCoords(null);
      setDropPinMode(false);
      await refreshMapData();
    } finally {
      setSubmitting(false);
    }
  };

  const resolveSingle = async (reportId: string) => {
    await api.resolveIssue(reportId, false);
    setSelectedEntity(null);
    await refreshMapData();
  };

  return (
    <AnimatePresence>
      {pendingDropCoords && (
        <motion.aside
          key="drop-modal"
          initial={{ opacity: 0, x: 16 }}
          animate={{ opacity: 1, x: 0 }}
          exit={{ opacity: 0, x: 12 }}
          transition={{ duration: 0.2, ease: [0.2, 0, 0, 1] }}
          className="fixed top-20 right-14 z-[1000] w-80 atelier-glass shadow-beautiful-lg rounded-[20px] p-4"
        >
          <div className="flex items-center justify-between border-b border-black/10 pb-2.5">
            <div className="flex items-center gap-1.5 font-extrabold text-sm text-[#D93814]">
              <MapPin className="h-4 w-4" aria-hidden="true" />
              <span>Report Issue at Pin</span>
            </div>
            <button
              type="button"
              aria-label="Close issue form"
              onClick={() => setPendingDropCoords(null)}
              className="rounded-lg p-1 hover:bg-black/5"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="mt-2 font-mono-tabular text-[11px] text-[#707873]">
            GPS: {pendingDropCoords[1]}, {pendingDropCoords[0]}
          </div>

          <form onSubmit={submitDroppedIssue} className="mt-3 space-y-3 text-xs">
            <div>
              <label htmlFor="drop-title" className="font-semibold block mb-1">
                What happened?
              </label>
              <input
                id="drop-title"
                type="text"
                required
                value={dropTitle}
                onChange={(e) => setDropTitle(e.target.value)}
                className="w-full rounded-xl border border-black/15 bg-white px-3 py-2"
              />
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label htmlFor="drop-type" className="font-semibold block mb-1">
                  Type
                </label>
                <select
                  id="drop-type"
                  value={dropCat}
                  onChange={(e) => setDropCat(e.target.value as any)}
                  className="w-full rounded-xl border border-black/15 bg-white px-2.5 py-2"
                >
                  <option value="blocked_drain">Blocked Drain</option>
                  <option value="pothole">Pothole</option>
                  <option value="road_blockage">Road Blocked</option>
                  <option value="streetlight">Dark Streetlight</option>
                </select>
              </div>
              <div>
                <label htmlFor="drop-sev" className="font-semibold block mb-1">
                  Urgency (1–5)
                </label>
                <input
                  id="drop-sev"
                  type="number"
                  min={1}
                  max={5}
                  value={dropSeverity}
                  onChange={(e) => setDropSeverity(Number(e.target.value))}
                  className="w-full rounded-xl border border-black/15 bg-white px-3 py-2 font-mono-tabular"
                />
              </div>
            </div>

            <label className="flex items-center gap-2 rounded-xl bg-white p-2.5 cursor-pointer shadow-beautiful-sm">
              <input
                type="checkbox"
                checked={blockRoad}
                onChange={(e) => setBlockRoad(e.target.checked)}
              />
              <span className="text-[11px] font-medium">
                Also mark nearest road as <b>BLOCKED</b>
              </span>
            </label>

            <button
              type="submit"
              disabled={submitting}
              className="tactile-press w-full rounded-xl bg-[#D93814] py-2.5 text-xs font-extrabold text-white shadow-beautiful-sm"
            >
              {submitting ? 'Saving to MongoDB...' : 'Save Problem to Map'}
            </button>
          </form>
        </motion.aside>
      )}

      {!pendingDropCoords && selectedEntity && (
        <motion.aside
          key={selectedEntity.id}
          initial={{ opacity: 0, x: 16 }}
          animate={{ opacity: 1, x: 0 }}
          exit={{ opacity: 0, x: 12 }}
          transition={{ duration: 0.2, ease: [0.2, 0, 0, 1] }}
          className="fixed top-20 right-14 z-[1000] w-88 max-w-[88vw] max-h-[68vh] atelier-glass shadow-beautiful-lg rounded-[20px] flex flex-col overflow-hidden"
        >
          <div className="flex items-start justify-between gap-2 border-b border-black/10 p-4">
            <div>
              <span className="inline-block rounded-md bg-[#EAE4D7] px-2 py-0.5 font-mono-tabular text-[10px] font-bold uppercase tracking-wider text-[#48504B]">
                {selectedEntity.kind} · {selectedEntity.corridor}
              </span>
              <h3 className="mt-1.5 text-sm font-extrabold text-[#141816] leading-snug">
                {selectedEntity.name}
              </h3>
            </div>
            <button
              type="button"
              aria-label="Close inspector"
              onClick={() => setSelectedEntity(null)}
              className="rounded-lg p-1 hover:bg-black/5"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="swiss-scroll overflow-y-auto p-4 space-y-3 text-xs">
            {selectedEntity.kind === 'road' && (
              <>
                <div className="grid grid-cols-3 gap-2 font-mono-tabular">
                  <div className="rounded-xl bg-white p-2.5 shadow-beautiful-sm">
                    <div className="text-[10px] text-[#707873]">Status</div>
                    <div className="font-bold uppercase">{selectedEntity.details.status}</div>
                  </div>
                  <div className="rounded-xl bg-white p-2.5 shadow-beautiful-sm">
                    <div className="text-[10px] text-[#707873]">Lanes</div>
                    <div className="font-bold">{selectedEntity.details.attributes?.lanes ?? 2}</div>
                  </div>
                  <div className="rounded-xl bg-white p-2.5 shadow-beautiful-sm">
                    <div className="text-[10px] text-[#707873]">Limit</div>
                    <div className="font-bold">{selectedEntity.details.attributes?.speed_limit ?? 40} km/h</div>
                  </div>
                </div>

                <div className="rounded-2xl bg-white p-3 shadow-beautiful-sm">
                  <div className="flex items-center gap-1.5 font-bold text-[#141816]">
                    <ShieldAlert className="h-3.5 w-3.5 text-[#D93814]" aria-hidden="true" />
                    <span>75-Meter Road Corridor Hazard Scan</span>
                  </div>
                  {loadingQ7 ? (
                    <div className="mt-2 h-10 rounded-xl bg-[#EAE4D7] animate-pulse" />
                  ) : q7Res && q7Res.data.length > 0 ? (
                    <div className="mt-2 space-y-2">
                      {q7Res.data.map((h: any) => (
                        <div
                          key={h.report_id}
                          className="rounded-xl bg-[#FDECE8] p-2.5 flex items-center justify-between gap-2"
                        >
                          <div>
                            <div className="font-semibold text-[#141816]">{h.title}</div>
                            <div className="text-[10px] text-[#48504B]">
                              {h.category.replace('_', ' ')} · Urgency {h.severity}/5
                            </div>
                          </div>
                          <button
                            type="button"
                            onClick={() => resolveSingle(h.report_id)}
                            className="tactile-press rounded-lg bg-white px-2.5 py-1 text-[10px] font-bold text-[#0D5C4D] shadow-beautiful-sm"
                          >
                            Fix It
                          </button>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="mt-2 text-[#0D5C4D] font-medium">
                      No open drains or potholes within 75m of this road.
                    </div>
                  )}
                  {q7Res && (
                    <XRayDrawer
                      meta={q7Res.meta}
                      pipeline={q7Res.pipeline}
                      explainStats={q7Res.explain_stats}
                    />
                  )}
                </div>
              </>
            )}

            {selectedEntity.kind === 'station' && (
              <div className="space-y-2.5">
                <p className="text-[#48504B] leading-relaxed">
                  Virtual sensor hub emitting air dust, car exhaust, and rain packets every 4 seconds.
                </p>
                {selectedEntity.details.latest_reading ? (
                  <div className="grid grid-cols-2 gap-2 font-mono-tabular">
                    <div className="rounded-xl bg-white p-2.5 shadow-beautiful-sm">
                      <div className="text-[10px] text-[#707873]">Air Dust (PM2.5)</div>
                      <div className="text-base font-bold text-[#0D5C4D]">
                        {selectedEntity.details.latest_reading.pm25} µg/m³
                      </div>
                    </div>
                    <div className="rounded-xl bg-white p-2.5 shadow-beautiful-sm">
                      <div className="text-[10px] text-[#707873]">Exhaust (CO)</div>
                      <div className="text-base font-bold">
                        {selectedEntity.details.latest_reading.co_ppm} ppm
                      </div>
                    </div>
                    <div className="rounded-xl bg-white p-2.5 shadow-beautiful-sm">
                      <div className="text-[10px] text-[#707873]">Temperature</div>
                      <div className="font-bold">{selectedEntity.details.latest_reading.temp_c} °C</div>
                    </div>
                    <div className="rounded-xl bg-white p-2.5 shadow-beautiful-sm">
                      <div className="text-[10px] text-[#707873]">Rain</div>
                      <div className="font-bold">{selectedEntity.details.latest_reading.rainfall_mm} mm/h</div>
                    </div>
                  </div>
                ) : (
                  <div className="text-[#707873]">Waiting for next telemetry packet...</div>
                )}
              </div>
            )}

            {selectedEntity.kind === 'issue' && (
              <div className="space-y-3">
                <div className="grid grid-cols-2 gap-2 font-mono-tabular">
                  <div className="rounded-xl bg-white p-2.5 shadow-beautiful-sm">
                    <div className="text-[10px] text-[#707873]">Urgency</div>
                    <div className="font-bold text-[#D93814]">{selectedEntity.details.severity} / 5</div>
                  </div>
                  <div className="rounded-xl bg-white p-2.5 shadow-beautiful-sm">
                    <div className="text-[10px] text-[#707873]">Category</div>
                    <div className="font-bold">{selectedEntity.details.category?.replace('_', ' ')}</div>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => resolveSingle(selectedEntity.id)}
                  className="tactile-press flex w-full items-center justify-center gap-1.5 rounded-xl bg-[#0D5C4D] py-2.5 text-xs font-extrabold text-white shadow-beautiful-sm"
                >
                  <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                  <span>Fix It &amp; Reopen Road (Safe Save)</span>
                </button>
              </div>
            )}

            {selectedEntity.kind === 'facility' && (
              <div className="rounded-xl bg-white p-3 shadow-beautiful-sm space-y-1">
                <div className="text-[10px] uppercase text-[#707873] font-bold">Public Facility</div>
                <div className="font-medium text-[#141816]">
                  Type: <b className="capitalize">{selectedEntity.details.category}</b>
                </div>
                {selectedEntity.details.attributes?.beds && (
                  <div>Hospital Beds: <b>{selectedEntity.details.attributes.beds}</b></div>
                )}
                {selectedEntity.details.attributes?.students && (
                  <div>Students: <b>{selectedEntity.details.attributes.students}</b></div>
                )}
              </div>
            )}
          </div>
        </motion.aside>
      )}
    </AnimatePresence>
  );
};
