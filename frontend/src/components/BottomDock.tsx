import React from 'react';
import { Database, Gauge, ShieldCheck, Terminal } from 'lucide-react';
import { motion } from 'motion/react';
import { LensId, useApp } from '../context/AppContext';

const TABS: {
  id: LensId;
  num: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}[] = [
  { id: 'schema', num: '01', label: 'Schema & Indexes', icon: Database },
  { id: 'queries', num: '02', label: 'Queries (15)', icon: Terminal },
  { id: 'acid_map', num: '03', label: 'ACID & Map', icon: ShieldCheck },
  { id: 'benchmarks', num: '04', label: 'Benchmarks', icon: Gauge },
];

export const BottomDock: React.FC = () => {
  const { activeLens, setActiveLens, setCascadeHighlight, setHighlightRadius } = useApp();

  const handleSwitch = (id: LensId) => {
    setActiveLens(id);
    if (id !== 'acid_map') {
      setCascadeHighlight(null);
      setHighlightRadius(null);
    }
  };

  return (
    <nav
      aria-label="Database workbench tabs"
      className="pointer-events-none fixed bottom-4 left-3.5 right-3.5 z-[1000] flex justify-center"
    >
      <div
        role="tablist"
        aria-label="Database Tabs"
        className="pointer-events-auto atelier-glass shadow-beautiful-md flex items-center gap-1 rounded-[20px] p-1.5"
      >
        {TABS.map((tab) => {
          const Icon = tab.icon;
          const active = activeLens === tab.id;
          return (
            <button
              key={tab.id}
              role="tab"
              aria-selected={active}
              type="button"
              onClick={() => handleSwitch(tab.id)}
              className={`relative flex items-center gap-2 rounded-[14px] px-4 py-2.5 text-left tactile-press whitespace-nowrap ${
                active ? 'text-[#FCFBF7]' : 'text-[#141816] hover:bg-black/[0.04]'
              }`}
            >
              {active && (
                <motion.span
                  layoutId="bottom-dock-pill"
                  transition={{ type: 'spring', duration: 0.25, bounce: 0 }}
                  className="absolute inset-0 rounded-[14px] bg-[#0D5C4D] shadow-beautiful-sm"
                />
              )}
              <Icon
                className={`relative z-10 h-4 w-4 shrink-0 ${active ? 'text-[#FCFBF7]' : 'text-[#0D5C4D]'}`}
                aria-hidden="true"
              />
              <span
                className={`relative z-10 font-mono-tabular text-[10px] font-bold ${
                  active ? 'text-emerald-200' : 'text-[#707873]'
                }`}
              >
                {tab.num}
              </span>
              <span className="relative z-10 text-xs font-bold leading-none">{tab.label}</span>
            </button>
          );
        })}
      </div>
    </nav>
  );
};
