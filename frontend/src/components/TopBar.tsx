import React from 'react';
import { Database, MapPinPlus, Radio } from 'lucide-react';
import { api } from '../api/client';
import { CORRIDORS, useApp } from '../context/AppContext';

export const TopBar: React.FC = () => {
  const {
    corridor,
    setCorridor,
    dropPinMode,
    setDropPinMode,
    simStatus,
    refreshMapData,
    setActiveLens,
  } = useApp();

  const toggleStream = async () => {
    await api.setSimulatorConfig(!simStatus.enabled, simStatus.interval_seconds);
    await refreshMapData();
  };

  return (
    <header className="pointer-events-none fixed top-3.5 left-3.5 right-3.5 z-[1000] flex items-center justify-between gap-3">
      {/* Left: Minimal Database Identity */}
      <div className="pointer-events-auto atelier-glass shadow-beautiful-sm flex items-center gap-2.5 rounded-2xl px-3.5 py-2">
        <div
          aria-hidden="true"
          className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#0D5C4D] text-[#FCFBF7]"
        >
          <Database className="h-3.5 w-3.5" />
        </div>
        <div>
          <h1 className="text-[14px] leading-none text-[#141816] font-extrabold tracking-tight">
            Abbottabad<span className="font-serif-editorial italic font-normal text-[#0D5C4D] text-[16px]">Ads</span>
          </h1>
          <div className="text-[9px] font-mono-tabular uppercase tracking-[0.1em] text-[#707873] mt-0.5 leading-none">
            MongoDB 7.0 · rs0
          </div>
        </div>
      </div>

      {/* Right: 3 Clean Controls (Area filter, Sensor stream, Drop Issue) */}
      <div className="pointer-events-auto flex items-center gap-2">
        <label className="atelier-glass shadow-beautiful-sm flex items-center gap-1.5 rounded-2xl px-3 py-1.5 text-xs">
          <span className="text-[#707873] font-medium hidden sm:inline">Area:</span>
          <select
            aria-label="Filter by Abbottabad corridor"
            value={corridor}
            onChange={(e) => setCorridor(e.target.value)}
            className="bg-transparent font-bold text-[#141816] outline-none cursor-pointer pr-1"
          >
            {CORRIDORS.map((c) => (
              <option key={c} value={c}>
                {c === 'All' ? 'All Abbottabad' : c}
              </option>
            ))}
          </select>
        </label>

        <button
          type="button"
          onClick={toggleStream}
          aria-pressed={simStatus.enabled}
          className="atelier-glass shadow-beautiful-sm tactile-press flex items-center gap-1.5 rounded-2xl px-3 py-2 text-xs font-semibold text-[#141816]"
        >
          <Radio
            className={`h-3.5 w-3.5 ${simStatus.enabled ? 'text-[#0D5C4D]' : 'text-[#707873]'}`}
            aria-hidden="true"
          />
          <span className="hidden sm:inline">{simStatus.enabled ? 'Sensors: Live' : 'Sensors: Paused'}</span>
        </button>

        <button
          type="button"
          onClick={() => {
            setDropPinMode(!dropPinMode);
            if (!dropPinMode) setActiveLens('acid_map');
          }}
          aria-pressed={dropPinMode}
          className={`shadow-beautiful-sm tactile-press flex items-center gap-1.5 rounded-2xl px-3 py-2 text-xs font-bold ${
            dropPinMode
              ? 'bg-[#D93814] text-white'
              : 'atelier-glass text-[#141816] hover:bg-white'
          }`}
        >
          <MapPinPlus className="h-3.5 w-3.5" aria-hidden="true" />
          <span>{dropPinMode ? 'Click Map to Pin' : 'Insert Issue'}</span>
        </button>
      </div>
    </header>
  );
};
