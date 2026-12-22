import React, { useEffect, useRef } from 'react';
import L from 'leaflet';
import { useApp } from '../context/AppContext';

export const CityMap: React.FC = () => {
  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layersRef = useRef<{
    wards: L.LayerGroup;
    roads: L.LayerGroup;
    facilities: L.LayerGroup;
    stations: L.LayerGroup;
    issues: L.LayerGroup;
    overlays: L.LayerGroup;
  } | null>(null);

  const {
    assets,
    stations,
    openIssues,
    corridor,
    dropPinMode,
    setPendingDropCoords,
    setSelectedEntity,
    highlightRadius,
    cascadeHighlight,
  } = useApp();

  const dropPinRef = useRef(dropPinMode);
  dropPinRef.current = dropPinMode;

  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return;

    const map = L.map(mapContainerRef.current, {
      center: [34.175, 73.229],
      zoom: 13,
      zoomControl: false,
    });

    L.control.zoom({ position: 'topright' }).addTo(map);

    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap · Abbottabad Cartographic Plate',
      maxZoom: 19,
    }).addTo(map);

    const layers = {
      wards: L.layerGroup().addTo(map),
      roads: L.layerGroup().addTo(map),
      facilities: L.layerGroup().addTo(map),
      stations: L.layerGroup().addTo(map),
      issues: L.layerGroup().addTo(map),
      overlays: L.layerGroup().addTo(map),
    };

    map.on('click', (e: L.LeafletMouseEvent) => {
      if (dropPinRef.current) {
        setPendingDropCoords([
          Number(e.latlng.lng.toFixed(6)),
          Number(e.latlng.lat.toFixed(6)),
        ]);
      }
    });

    mapRef.current = map;
    layersRef.current = layers;

    return () => {
      map.remove();
      mapRef.current = null;
      layersRef.current = null;
    };
  }, [setPendingDropCoords]);

  useEffect(() => {
    const el = mapContainerRef.current;
    if (!el) return;
    el.style.cursor = dropPinMode ? 'crosshair' : 'grab';
  }, [dropPinMode]);

  useEffect(() => {
    const layers = layersRef.current;
    if (!layers) return;

    layers.wards.clearLayers();
    layers.roads.clearLayers();
    layers.facilities.clearLayers();
    layers.stations.clearLayers();
    layers.issues.clearLayers();
    layers.overlays.clearLayers();

    const matchesCorridor = (c: string) => corridor === 'All' || c === corridor;

    // 1. Ward Polygons
    assets
      .filter((f) => f.properties.category === 'ward')
      .forEach((ward) => {
        const coords = ward.geometry.coordinates[0].map((p: [number, number]) => [p[1], p[0]] as [number, number]);
        const active = matchesCorridor(ward.properties.corridor);
        L.polygon(coords, {
          color: active && corridor !== 'All' ? '#0D5C4D' : '#8C897E',
          weight: active && corridor !== 'All' ? 1.5 : 0.85,
          dashArray: '3 5',
          fillColor: active && corridor !== 'All' ? '#0D5C4D' : '#707873',
          fillOpacity: active && corridor !== 'All' ? 0.08 : 0.015,
          interactive: false,
        }).addTo(layers.wards);
      });

    // 2. Road LineStrings (Lithographic ink lines with warm vellum casing)
    assets
      .filter((f) => f.properties.category === 'road')
      .forEach((road) => {
        const p = road.properties;
        const latlngs = road.geometry.coordinates.map((pt: [number, number]) => [pt[1], pt[0]] as [number, number]);
        const hopLevel = cascadeHighlight?.hops[p.asset_id];
        const isOrigin = cascadeHighlight?.originId === p.asset_id;

        let color = '#0D5C4D'; // Deep Pine = Healthy arterial
        let weight = 4;
        let dashArray: string | undefined = undefined;

        if (isOrigin) {
          color = '#141816';
          weight = 7;
        } else if (hopLevel !== undefined) {
          color = '#D93814';
          weight = Math.max(4, 7 - hopLevel);
          if (hopLevel > 1) dashArray = '8 5';
        } else if (p.status === 'blocked') {
          color = '#D93814';
          weight = 6;
        } else if (p.status === 'congested') {
          color = '#B26B00';
          weight = 5;
        }

        const opacity = matchesCorridor(p.corridor) || hopLevel !== undefined || isOrigin ? 0.92 : 0.28;

        if (opacity > 0.5) {
          L.polyline(latlngs, {
            color: '#FCFBF7',
            weight: weight + 3.5,
            opacity: 0.85,
            interactive: false,
            lineCap: 'round',
          }).addTo(layers.roads);
        }

        const poly = L.polyline(latlngs, { color, weight, opacity, dashArray, lineCap: 'round' }).addTo(layers.roads);
        poly.bindTooltip(
          `<div style="font-family:Plus Jakarta Sans,sans-serif;font-size:11px;"><strong>${p.name}</strong><br/><span style="color:#48504B">${p.status.toUpperCase()}${hopLevel ? ` · Hop +${hopLevel}` : ''}</span></div>`,
          { sticky: true }
        );
        poly.on('click', (ev) => {
          if (dropPinRef.current) return;
          L.DomEvent.stopPropagation(ev);
          setSelectedEntity({
            kind: 'road',
            id: p.asset_id,
            name: p.name,
            corridor: p.corridor,
            details: p,
          });
        });
      });

    // 3. Facilities (Swiss Drafting Badges)
    assets
      .filter((f) => ['hospital', 'school', 'depot'].includes(f.properties.category))
      .forEach((fac) => {
        const p = fac.properties;
        const [lon, lat] = fac.geometry.coordinates;
        const isHosp = p.category === 'hospital';
        const isSchool = p.category === 'school';
        const bg = isHosp ? '#1849D6' : isSchool ? '#141816' : '#0D5C4D';
        const letter = isHosp ? 'H' : isSchool ? 'S' : 'D';
        const faded = !matchesCorridor(p.corridor);

        const icon = L.divIcon({
          className: '',
          html: `<div style="opacity:${faded ? 0.45 : 1};width:22px;height:22px;border-radius:7px;background:${bg};color:#FCFBF7;font-size:10px;font-weight:800;display:flex;align-items:center;justify-content:center;border:2px solid #FCFBF7;box-shadow:0 2px 6px rgba(20,24,22,0.28);">${letter}</div>`,
          iconSize: [22, 22],
          iconAnchor: [11, 11],
        });

        const marker = L.marker([lat, lon], { icon }).addTo(layers.facilities);
        const tag = isHosp ? 'Hospital' : isSchool ? 'School / University' : 'Repair Depot';
        marker.bindTooltip(`<strong>${p.name}</strong><br/>${tag} · ${p.corridor}`);
        marker.on('click', (ev) => {
          if (dropPinRef.current) return;
          L.DomEvent.stopPropagation(ev);
          setSelectedEntity({
            kind: 'facility',
            id: p.asset_id,
            name: p.name,
            corridor: p.corridor,
            details: { ...p, coordinates: [lon, lat] },
          });
        });
      });

    // 4. Virtual Monitoring Stations (Vellum Live PM2.5 Instrument Tags)
    stations.forEach((st) => {
      const [lon, lat] = st.location.coordinates;
      const pm25 = st.latest_reading?.pm25 ?? 0;
      const isHigh = pm25 > 120;
      const icon = L.divIcon({
        className: '',
        html: `<div style="display:inline-flex;align-items:center;gap:4px;padding:2px 7px;border-radius:999px;background:${isHigh ? '#FDECE8' : 'rgba(252,250,245,0.96)'};border:1px solid ${isHigh ? '#D93814' : 'rgba(20,24,22,0.18)'};box-shadow:0 2px 6px rgba(20,24,22,0.12);font-family:'JetBrains Mono',monospace;font-size:10px;font-weight:700;color:${isHigh ? '#D93814' : '#141816'};white-space:nowrap;">
          <span style="width:6px;height:6px;border-radius:999px;background:${isHigh ? '#D93814' : '#0D5C4D'};"></span>
          <span>${pm25 ? Math.round(pm25) : '—'}</span>
        </div>`,
        iconSize: [46, 20],
        iconAnchor: [23, 10],
      });
      const m = L.marker([lat, lon], { icon }).addTo(layers.stations);
      m.bindTooltip(`<strong>${st.name}</strong><br/>Virtual Sensor · PM2.5: <b>${pm25 || '—'}</b> µg/m³`);
      m.on('click', (ev) => {
        if (dropPinRef.current) return;
        L.DomEvent.stopPropagation(ev);
        setSelectedEntity({
          kind: 'station',
          id: st.station_id,
          name: st.name,
          corridor: st.corridor,
          details: st,
        });
      });
    });

    // 5. Open Issues (Vermilion Pulsing Pins)
    openIssues
      .filter((iss) => matchesCorridor(iss.corridor))
      .forEach((iss) => {
        const [lon, lat] = iss.location.coordinates;
        const isHigh = iss.severity >= 4;
        const dotColor = isHigh ? '#D93814' : '#B26B00';

        const icon = L.divIcon({
          className: '',
          html: `<div style="position:relative;width:18px;height:18px;display:flex;align-items:center;justify-content:center;">
            ${isHigh ? `<span class="issue-pulse-ring" style="position:absolute;inset:0;border-radius:999px;background:${dotColor};"></span>` : ''}
            <span style="position:relative;width:${isHigh ? 12 : 10}px;height:${isHigh ? 12 : 10}px;border-radius:999px;background:${dotColor};border:2px solid #FCFBF7;box-shadow:0 1px 4px rgba(20,24,22,0.35);"></span>
          </div>`,
          iconSize: [18, 18],
          iconAnchor: [9, 9],
        });

        const marker = L.marker([lat, lon], { icon }).addTo(layers.issues);
        marker.bindTooltip(
          `<strong>${iss.title}</strong><br/>Urgency ${iss.severity}/5 · ${iss.category.replace('_', ' ')}`
        );
        marker.on('click', (ev) => {
          if (dropPinRef.current) return;
          L.DomEvent.stopPropagation(ev);
          setSelectedEntity({
            kind: 'issue',
            id: iss.report_id,
            name: iss.title,
            corridor: iss.corridor,
            details: iss,
          });
        });
      });

    // 6. Q1 Radius Highlight Circle
    if (highlightRadius) {
      L.circle([highlightRadius.coords[1], highlightRadius.coords[0]], {
        radius: highlightRadius.radiusM,
        color: '#0D5C4D',
        weight: 2,
        dashArray: '6 5',
        fillColor: '#0D5C4D',
        fillOpacity: 0.08,
        interactive: false,
      }).addTo(layers.overlays);
    }
  }, [assets, stations, openIssues, corridor, highlightRadius, cascadeHighlight, setSelectedEntity]);

  return (
    <div className="relative h-full w-full">
      <div ref={mapContainerRef} className="h-full w-full z-0" aria-label="Abbottabad Interactive City Map" />

      {/* Subtle Warm Architectural Coordinate Frame Overlay */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-2 z-[450] rounded-[24px] border border-[#141816]/[0.07]"
      />

      {dropPinMode && (
        <div
          role="status"
          className="pointer-events-none absolute top-22 left-1/2 -translate-x-1/2 z-[1000] rounded-full bg-[#D93814] px-4 py-2 text-xs font-bold text-white shadow-beautiful-md"
        >
          Click anywhere on the Abbottabad plate to drop a new issue
        </div>
      )}

      {/* Engraved Swiss Compass & Elevation Cartographic Legend */}
      <div className="pointer-events-none hidden lg:flex fixed bottom-20 right-3 z-[900] items-center gap-3.5 rounded-2xl atelier-glass px-3.5 py-2 text-[10px] font-semibold text-[#48504B] shadow-beautiful-sm">
        <div className="flex items-center gap-2 pr-3 border-r border-black/10">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <circle cx="12" cy="12" r="9.5" stroke="#141816" strokeOpacity="0.25" strokeWidth="1" />
            <path d="M12 2.5L14.3 12L12 10.2L9.7 12L12 2.5Z" fill="#D93814" />
            <path d="M12 21.5L14.3 12L12 13.8L9.7 12L12 21.5Z" fill="#141816" fillOpacity="0.35" />
          </svg>
          <div className="font-mono-tabular leading-tight">
            <div className="text-[9px] font-bold text-[#141816]">34.17°N · 73.23°E</div>
            <div className="text-[9px] text-[#707873]">ALT 1,256m · ATD</div>
          </div>
        </div>
        <span className="flex items-center gap-1.5">
          <span className="h-2 w-3 rounded-full bg-[#0D5C4D]" /> Clear
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2 w-3 rounded-full bg-[#B26B00]" /> Slow
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2 w-3 rounded-full bg-[#D93814]" /> Blocked
        </span>
        <span className="flex items-center gap-1.5">
          <span className="inline-flex h-3.5 w-3.5 items-center justify-center rounded bg-[#1849D6] text-[8px] font-bold text-white">H</span>
          Hospital
        </span>
      </div>
    </div>
  );
};
