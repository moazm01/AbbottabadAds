import React, { useState } from 'react';
import { BellRing, ChevronLeft, ChevronRight, X } from 'lucide-react';
import { AnimatePresence, MotionConfig, motion } from 'motion/react';
import { BottomDock } from './components/BottomDock';
import { CityMap } from './components/CityMap';
import { EntityInspector } from './components/EntityInspector';
import { TopBar } from './components/TopBar';
import { AppProvider, useApp } from './context/AppContext';
import { ControlRoomLens } from './lenses/ControlRoomLens';
import { FixFirstLens } from './lenses/FixFirstLens';
import { QueryWorkbenchLens } from './lenses/QueryWorkbenchLens';
import { SchemaEngineLens } from './lenses/SchemaEngineLens';

const DashboardShell: React.FC = () => {
  const { activeLens, alerts, dismissAlert } = useApp();
  const [drawerOpen, setDrawerOpen] = useState(true);

  const renderSidePanel = () => {
    switch (activeLens) {
      case 'schema':
        return <SchemaEngineLens />;
      case 'acid_map':
        return <FixFirstLens />;
      case 'benchmarks':
        return <ControlRoomLens />;
      default:
        return null;
    }
  };

  return (
    <div className="relative h-screen w-screen overflow-hidden bg-[#F3EFE6]">
      {/* Abbottabad OpenStreetMap Base */}
      <main className="h-full w-full">
        <CityMap />
      </main>

      {/* Minimal Top Bar */}
      <TopBar />

      {/* Live Change Stream Alerts */}
      <div
        aria-live="polite"
        className="pointer-events-none fixed top-20 right-3 sm:right-14 z-[1100] flex flex-col gap-2 w-72 sm:w-80 max-w-[85vw]"
      >
        <AnimatePresence>
          {alerts.map((al) => (
            <motion.div
              key={al.id}
              initial={{ opacity: 0, y: -10, scale: 0.97 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: -8, scale: 0.97 }}
              transition={{ duration: 0.2, ease: [0.2, 0, 0, 1] }}
              className={`pointer-events-auto atelier-glass shadow-beautiful-md rounded-2xl p-3 text-xs flex items-start justify-between gap-2 ${
                al.kind === 'issue_resolved' ? 'bg-[#E5F2EE]/95' : 'bg-[#FDECE8]/95'
              }`}
            >
              <div className="flex items-start gap-2">
                <BellRing
                  aria-hidden="true"
                  className={`h-4 w-4 shrink-0 mt-0.5 ${
                    al.kind === 'issue_resolved' ? 'text-[#0D5C4D]' : 'text-[#D93814]'
                  }`}
                />
                <div>
                  <div className="font-mono-tabular text-[9px] font-bold uppercase tracking-wider text-[#707873]">
                    {al.source}
                  </div>
                  <div className="font-bold text-[#141816] leading-snug mt-0.5">{al.title}</div>
                </div>
              </div>
              <button
                type="button"
                aria-label="Dismiss alert"
                onClick={() => dismissAlert(al.id)}
                className="rounded-lg p-1 hover:bg-black/5"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>

      {/* Full-Width Query Workbench when Tab 02 (Queries) is active */}
      {activeLens === 'queries' ? (
        <QueryWorkbenchLens />
      ) : (
        <div className="pointer-events-none fixed top-20 bottom-22 left-3.5 z-[950] flex items-start gap-2">
          <AnimatePresence initial={false}>
            {drawerOpen && (
              <motion.aside
                key="left-drawer"
                initial={{ opacity: 0, x: -16 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: -16 }}
                transition={{ duration: 0.2, ease: [0.2, 0, 0, 1] }}
                aria-label="Active database module"
                className="pointer-events-auto atelier-glass shadow-beautiful-md h-full w-[360px] sm:w-[390px] max-w-[90vw] rounded-[20px] flex flex-col overflow-hidden"
              >
                <div className="swiss-scroll flex-1 overflow-y-auto p-4">
                  {renderSidePanel()}
                </div>
              </motion.aside>
            )}
          </AnimatePresence>

          <button
            type="button"
            onClick={() => setDrawerOpen((o) => !o)}
            aria-expanded={drawerOpen}
            aria-label={drawerOpen ? 'Hide side panel' : 'Show side panel'}
            className="pointer-events-auto atelier-glass shadow-beautiful-sm tactile-press mt-3 flex h-9 w-8 items-center justify-center rounded-xl text-[#141816] hover:bg-white"
          >
            {drawerOpen ? <ChevronLeft className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
          </button>
        </div>
      )}

      {/* Right Floating Road/Issue Inspector */}
      <EntityInspector />

      {/* Minimal 4-Tab Bottom Dock */}
      <BottomDock />
    </div>
  );
};

export default function App() {
  return (
    <MotionConfig reducedMotion="user">
      <AppProvider>
        <DashboardShell />
      </AppProvider>
    </MotionConfig>
  );
}
