import React, { useState } from 'react';
import { Check, ChevronDown, ChevronRight, Copy, Database, Zap } from 'lucide-react';
import { AnimatePresence, motion } from 'motion/react';
import { ExplainStats, QueryMeta } from '../api/client';
import { useApp } from '../context/AppContext';

interface XRayDrawerProps {
  meta: QueryMeta;
  pipeline: Record<string, any>[];
  explainStats: ExplainStats | null;
}

export const XRayDrawer: React.FC<XRayDrawerProps> = ({ meta, pipeline, explainStats }) => {
  const { xrayMode } = useApp();
  const [showPipeline, setShowPipeline] = useState(false);
  const [copied, setCopied] = useState(false);

  const copyPipeline = () => {
    navigator.clipboard.writeText(JSON.stringify(pipeline, null, 2));
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <AnimatePresence initial={false}>
      {xrayMode && (
        <motion.div
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -4 }}
          transition={{ duration: 0.2, ease: [0.2, 0, 0, 1] }}
          className="mt-3 rounded-[14px] bg-[#141816] p-3.5 text-xs text-stone-100 shadow-beautiful-md"
        >
          <div className="flex items-center justify-between gap-2 border-b border-white/10 pb-2">
            <div className="flex items-center gap-1.5 font-mono-tabular font-bold uppercase tracking-wider text-emerald-300 text-[10px] min-w-0">
              <Database className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span className="truncate">{meta.title}</span>
            </div>
            {explainStats && (
              <div className="flex items-center gap-1 font-mono-tabular shrink-0">
                <span
                  className={`rounded-md px-1.5 py-0.5 text-[10px] font-bold ${
                    explainStats.scan_type === 'IXSCAN'
                      ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-400/30'
                      : 'bg-orange-500/20 text-orange-300 border border-orange-400/30'
                  }`}
                >
                  {explainStats.scan_type}
                </span>
                <span className="rounded-md bg-white/10 px-1.5 py-0.5 text-[10px] text-stone-200">
                  {explainStats.docs_examined} docs
                </span>
                <span className="rounded-md bg-white/10 px-1.5 py-0.5 text-[10px] text-stone-200 flex items-center gap-0.5">
                  <Zap className="h-2.5 w-2.5 text-emerald-300" aria-hidden="true" />
                  {explainStats.execution_time_ms}ms
                </span>
              </div>
            )}
          </div>

          <p className="mt-2 text-[11px] leading-relaxed text-white">
            {meta.kid_explanation}
          </p>

          <p className="mt-1.5 text-[10.5px] leading-relaxed text-stone-400">
            <span className="font-semibold text-stone-200">MongoDB Mechanism: </span>
            {meta.db_concept}
          </p>

          <div className="mt-2 flex flex-wrap gap-1">
            {meta.collections.map((c) => (
              <span
                key={c}
                className="rounded-md bg-white/10 px-1.5 py-0.5 font-mono-tabular text-[10px] text-stone-200"
              >
                {c}
              </span>
            ))}
            {meta.operators.map((op) => (
              <span
                key={op}
                className="rounded-md bg-emerald-500/15 border border-emerald-400/25 px-1.5 py-0.5 font-mono-tabular text-[10px] text-emerald-300"
              >
                {op}
              </span>
            ))}
          </div>

          <div className="mt-2.5 flex items-center justify-between">
            <button
              type="button"
              onClick={() => setShowPipeline((s) => !s)}
              className="flex items-center gap-1 text-[11px] font-bold text-emerald-300 hover:text-emerald-200"
            >
              {showPipeline ? (
                <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              <span>{showPipeline ? 'Hide Pipeline JSON' : 'Inspect Pipeline JSON'}</span>
            </button>
            {showPipeline && (
              <button
                type="button"
                onClick={copyPipeline}
                className="tactile-press flex items-center gap-1 rounded-lg bg-white/10 px-2 py-0.5 text-[10px] font-semibold text-white hover:bg-white/20"
              >
                {copied ? <Check className="h-3 w-3 text-emerald-300" /> : <Copy className="h-3 w-3" />}
                <span>{copied ? 'Copied' : 'Copy'}</span>
              </button>
            )}
          </div>

          {showPipeline && (
            <pre className="swiss-scroll mt-2 max-h-48 overflow-auto rounded-xl bg-black/60 p-3 font-mono-tabular text-[10px] leading-relaxed text-emerald-100 border border-white/10">
              {JSON.stringify(pipeline, null, 2)}
            </pre>
          )}
        </motion.div>
      )}
    </AnimatePresence>
  );
};
