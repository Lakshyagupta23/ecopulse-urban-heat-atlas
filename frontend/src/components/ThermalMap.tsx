import { useEffect, useRef } from 'react';
import L from 'leaflet';
import { Building2, Eye, Leaf, Trees, X } from 'lucide-react';
import type { BasemapId, CellAfterState, GridCell, InterventionKind, LayerId } from '../types';

interface ThermalMapProps {
  bbox: { south: number; north: number; west: number; east: number };
  cells: GridCell[];
  afterStates: Record<string, CellAfterState> | null;
  placements: Record<string, InterventionKind>;
  layer: LayerId;
  onChangeLayer: (layer: LayerId) => void;
  basemap: BasemapId;
  onChangeBasemap: (basemap: BasemapId) => void;
  theme: 'dark' | 'light';
  compareMode: 'after' | 'before';
  onChangeCompareMode: (mode: 'after' | 'before') => void;
  selectedCell: GridCell | null;
  drawerOpen: boolean;
  onCloseDrawer: () => void;
  focusToken: number;
  onSelectCell: (cellId: string) => void;
  onToggleIntervention: (kind: InterventionKind) => void;
  busy: boolean;
  ambientTempC: number;
}

function lerpColor(a: string, b: string, t: number): string {
  const c = Math.max(0, Math.min(1, t));
  const ah = parseInt(a.slice(1), 16);
  const bh = parseInt(b.slice(1), 16);
  const ar = (ah >> 16) & 255;
  const ag = (ah >> 8) & 255;
  const ab = ah & 255;
  const br = (bh >> 16) & 255;
  const bg = (bh >> 8) & 255;
  const bb = bh & 255;
  const rr = Math.round(ar + (br - ar) * c);
  const rg = Math.round(ag + (bg - ag) * c);
  const rb = Math.round(ab + (bb - ab) * c);
  return `#${((1 << 24) + (rr << 16) + (rg << 8) + rb).toString(16).slice(1)}`;
}

function thermalColor(norm: number): string {
  const t = Math.max(0, Math.min(1, norm));
  if (t < 0.26) return lerpColor('#06b6d4', '#34d399', t / 0.26);
  if (t < 0.52) return lerpColor('#34d399', '#facc15', (t - 0.26) / 0.26);
  if (t < 0.78) return lerpColor('#facc15', '#f97316', (t - 0.52) / 0.26);
  return lerpColor('#f97316', '#f43f5e', (t - 0.78) / 0.22);
}

function getCellFill(
  cell: GridCell,
  after: CellAfterState | undefined,
  layer: LayerId,
  minDelta: number,
  maxDelta: number,
  showingBefore: boolean,
): { color: string; opacity: number } {
  const effectiveDelta = !showingBefore && after ? after.delta_t_c : cell.delta_t_c;
  const span = Math.max(0.5, maxDelta - minDelta);

  if (layer === 'green') {
    return {
      color:
        cell.green_cover < 0.5
          ? lerpColor('#eef1ef', '#86be9f', cell.green_cover * 2)
          : lerpColor('#86be9f', '#0f5246', (cell.green_cover - 0.5) * 2),
      opacity: 0.5,
    };
  }
  if (layer === 'building') {
    return {
      color:
        cell.road_impervious < 0.5
          ? lerpColor('#f3f5f4', '#d49d6a', cell.road_impervious * 2)
          : lerpColor('#d49d6a', '#8e3529', (cell.road_impervious - 0.5) * 2),
      opacity: 0.5,
    };
  }
  if (layer === 'plan' && !showingBefore) {
    if (after?.intervention === 'pocket_park') return { color: '#0d4438', opacity: 0.64 };
    if (after?.intervention === 'tree') return { color: '#156d57', opacity: 0.56 };
    if (after?.intervention === 'cool_roof') return { color: '#235c7c', opacity: 0.6 };
    if (after && after.cooling_applied_c > 0.05) return { color: '#8ac7b7', opacity: 0.42 };
    return { color: thermalColor((effectiveDelta - minDelta) / span), opacity: 0.26 };
  }

  return {
    color: thermalColor((effectiveDelta - minDelta) / span),
    opacity: 0.44,
  };
}

const PIN_SVGS: Record<InterventionKind, string> = {
  tree: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22v-7"/><path d="M8 15h8l-4-6 3-1-3-5-3 5 3 1-4 6Z"/></svg>',
  cool_roof: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M3 10.5 12 3l9 7.5"/><path d="M5 10v10h14V10"/></svg>',
  pocket_park: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10Z"/><path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12"/></svg>',
};

const LANDMARK_LABELS: Array<{ label: string; lat: number; lon: number }> = [
  { label: 'Central Park', lat: 28.6328, lon: 77.2197 },
  { label: 'Rajiv Chowk', lat: 28.6305, lon: 77.2162 },
  { label: 'Barakhamba Rd', lat: 28.6296, lon: 77.2255 },
  { label: 'Janpath Market', lat: 28.6267, lon: 77.2188 },
  { label: 'Jantar Mantar', lat: 28.6271, lon: 77.2145 },
  { label: 'Minto Road', lat: 28.6395, lon: 77.222 },
  { label: 'Paharganj', lat: 28.6408, lon: 77.2072 },
];

function riskClass(level: string): string {
  return `is-${level.toLowerCase()}`;
}

export default function ThermalMap({
  bbox,
  cells,
  afterStates,
  placements,
  layer,
  onChangeLayer,
  basemap,
  onChangeBasemap,
  theme,
  compareMode,
  onChangeCompareMode,
  selectedCell,
  drawerOpen,
  onCloseDrawer,
  focusToken,
  onSelectCell,
  onToggleIntervention,
  busy,
  ambientTempC,
}: ThermalMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const tileGroupRef = useRef<L.LayerGroup | null>(null);
  const gridLayerRef = useRef<L.LayerGroup | null>(null);
  const landmarkGroupRef = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, {
      zoomControl: true,
      minZoom: 13,
      maxZoom: 18,
    });
    const bounds = L.latLngBounds([bbox.south, bbox.west], [bbox.north, bbox.east]);
    map.fitBounds(bounds, { paddingTopLeft: [370, 36], paddingBottomRight: [40, 36] });
    tileGroupRef.current = L.layerGroup().addTo(map);
    gridLayerRef.current = L.layerGroup().addTo(map);
    landmarkGroupRef.current = L.layerGroup().addTo(map);

    for (const lm of LANDMARK_LABELS) {
      const icon = L.divIcon({
        className: '',
        html: `<span class="cp-landmark-tag">${lm.label}</span>`,
        iconSize: [0, 0],
        iconAnchor: [38, 10],
      });
      L.marker([lm.lat, lm.lon], { icon, interactive: false, zIndexOffset: 200 }).addTo(
        landmarkGroupRef.current,
      );
    }

    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
      tileGroupRef.current = null;
      gridLayerRef.current = null;
      landmarkGroupRef.current = null;
    };
  }, [bbox.east, bbox.north, bbox.south, bbox.west]);

  useEffect(() => {
    const group = tileGroupRef.current;
    if (!group) return;
    group.clearLayers();
    const cartoKey = import.meta.env.VITE_CARTO_API_KEY as string | undefined;

    if (cartoKey) {
      const style =
        theme === 'dark'
          ? basemap === 'atlas'
            ? 'dark_all'
            : 'voyager'
          : basemap === 'atlas'
            ? 'light_all'
            : 'voyager';
      L.tileLayer(
        `https://basemaps.cartocdn.com/rastertiles/${style}/{z}/{x}/{y}{r}.png?key=${encodeURIComponent(cartoKey)}`,
        { attribution: '&copy; OpenStreetMap &copy; CARTO', maxZoom: 19 },
      ).addTo(group);
      return;
    }

    if (basemap === 'atlas') {
      L.tileLayer(
        'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}',
        { attribution: 'Tiles &copy; Esri &copy; OpenStreetMap', maxZoom: 16 },
      ).addTo(group);
      L.tileLayer(
        'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}',
        { maxZoom: 16, opacity: 0.9 },
      ).addTo(group);
    } else {
      L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; OpenStreetMap contributors',
        maxZoom: 19,
      }).addTo(group);
    }
  }, [basemap, theme]);

  useEffect(() => {
    if (!focusToken || !selectedCell || !mapRef.current) return;
    mapRef.current.flyTo([selectedCell.lat, selectedCell.lon], Math.max(mapRef.current.getZoom(), 15), {
      duration: 0.55,
    });
  }, [focusToken, selectedCell]);

  const showingBefore = compareMode === 'before';
  const hasPlan = Boolean(afterStates && Object.keys(placements).length > 0);

  useEffect(() => {
    const group = gridLayerRef.current;
    if (!group || cells.length === 0) return;
    group.clearLayers();

    const deltas = cells.map((c) => c.delta_t_c);
    const minDelta = Math.min(...deltas);
    const maxDelta = Math.max(...deltas);
    const hotspotIds = new Set(
      [...cells]
        .sort((a, b) => b.risk_score - a.risk_score)
        .slice(0, 3)
        .map((c) => c.id),
    );

    for (const cell of cells) {
      const after = afterStates ? afterStates[cell.id] : undefined;
      const isSelected = selectedCell?.id === cell.id && drawerOpen;
      const appliedKind = !showingBefore ? placements[cell.id] : undefined;
      const { color, opacity } = getCellFill(cell, after, layer, minDelta, maxDelta, showingBefore);

      const rect = L.rectangle(cell.bounds, {
        fillColor: color,
        fillOpacity: isSelected ? Math.min(0.84, opacity + 0.24) : opacity,
        color: isSelected ? '#17201d' : appliedKind ? '#0a3c33' : '#ffffff',
        weight: isSelected ? 2.6 : appliedKind ? 1.4 : 0.35,
        opacity: isSelected ? 1 : appliedKind ? 0.9 : 0.32,
      });

      const effTemp = !showingBefore && after ? after.predicted_temp_c : cell.predicted_temp_c;
      const effDelta = !showingBefore && after ? after.delta_t_c : cell.delta_t_c;
      const effRisk = !showingBefore && after ? after.risk_level : cell.risk_level;
      const actionLine = appliedKind ? `<br/><strong>Planned:</strong> ${appliedKind.replace('_', ' ')}` : '';
      rect.bindTooltip(
        `<strong>${cell.zone_name}</strong><br/>${effTemp.toFixed(1)} °C (${effDelta >= 0 ? '+' : ''}${effDelta.toFixed(2)}°) - ${effRisk}<br/>Paved: ${(cell.road_impervious * 100).toFixed(0)}% · Green: ${(cell.green_cover * 100).toFixed(0)}%${actionLine}`,
        { className: 'eco-tooltip', sticky: true, direction: 'top' },
      );

      rect.on('click', () => onSelectCell(cell.id));
      rect.addTo(group);

      if (appliedKind) {
        const icon = L.divIcon({
          className: '',
          html: `<div class="eco-pin is-${appliedKind}">${PIN_SVGS[appliedKind]}</div>`,
          iconSize: [25, 25],
          iconAnchor: [12, 12],
        });
        L.marker([cell.lat, cell.lon], { icon, interactive: false }).addTo(group);
      } else if (hotspotIds.has(cell.id) && (layer === 'temp' || layer === 'delta')) {
        const pulseIcon = L.divIcon({
          className: '',
          html: '<div class="hotspot-pulse"></div>',
          iconSize: [26, 26],
          iconAnchor: [13, 13],
        });
        L.marker([cell.lat, cell.lon], { icon: pulseIcon, interactive: false }).addTo(group);
      }
    }
  }, [cells, afterStates, placements, layer, selectedCell, drawerOpen, onSelectCell, showingBefore]);

  const temps = cells.map((c) => c.predicted_temp_c);
  const minTemp = temps.length ? Math.min(...temps) : ambientTempC;
  const maxTemp = temps.length ? Math.max(...temps) : ambientTempC;

  const selAfter = selectedCell && !showingBefore && afterStates ? afterStates[selectedCell.id] : undefined;
  const selTemp = selAfter ? selAfter.predicted_temp_c : selectedCell?.predicted_temp_c ?? 0;
  const selDelta = selAfter ? selAfter.delta_t_c : selectedCell?.delta_t_c ?? 0;
  const selRisk = selAfter ? selAfter.risk_level : selectedCell?.risk_level ?? 'Cool';
  const selApplied = selectedCell ? placements[selectedCell.id] : undefined;

  const legendTitle =
    layer === 'green' ? 'Green Cover' : layer === 'building' ? 'Paved Surface' : showingBefore ? 'Baseline Temp' : 'Surface Temp';
  const rampClass = layer === 'green' ? 'is-green' : layer === 'building' ? 'is-bldg' : 'is-thermal';
  const lowLbl = layer === 'green' || layer === 'building' ? '0%' : `${minTemp.toFixed(0)}°C`;
  const highLbl = layer === 'green' ? '95%' : layer === 'building' ? '98%' : `${maxTemp.toFixed(0)}°C`;

  return (
    <>
      <div ref={containerRef} className="map-canvas" />

      <div className="map-controls-top">
        {hasPlan && (
          <div className="float-bar" aria-label="Compare before and after">
            <button
              type="button"
              className={`float-pill is-compare ${compareMode === 'before' ? 'is-active' : ''}`}
              onClick={() => onChangeCompareMode('before')}
            >
              <Eye size={13} /> Before
            </button>
            <button
              type="button"
              className={`float-pill is-compare ${compareMode === 'after' ? 'is-active' : ''}`}
              onClick={() => onChangeCompareMode('after')}
            >
              After Plan
            </button>
          </div>
        )}
        <div className="float-bar" role="tablist" aria-label="Map layers">
          {(
            [
              ['temp', 'Heat Risk'],
              ['building', 'Concrete'],
              ['green', 'Green Cover'],
              ['plan', 'Cooling Plan'],
            ] as Array<[LayerId, string]>
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              className={`float-pill ${layer === id ? 'is-active' : ''}`}
              onClick={() => onChangeLayer(id)}
            >
              {label}
            </button>
          ))}
        </div>
        <div className="float-bar" aria-label="Basemap style">
          <button
            type="button"
            className={`float-pill ${basemap === 'atlas' ? 'is-active' : ''}`}
            onClick={() => onChangeBasemap('atlas')}
          >
            Atlas
          </button>
          <button
            type="button"
            className={`float-pill ${basemap === 'streets' ? 'is-active' : ''}`}
            onClick={() => onChangeBasemap('streets')}
          >
            Streets
          </button>
        </div>
      </div>

      {selectedCell && drawerOpen && (
        <aside className="block-drawer" aria-label="Selected block details">
          <div className="drawer-top">
            <h3 className="drawer-zone">{selectedCell.zone_name}</h3>
            <button type="button" className="drawer-close" onClick={onCloseDrawer} aria-label="Close block inspector">
              <X size={15} />
            </button>
          </div>

          <div className="drawer-badges">
            <span className={`risk-badge ${riskClass(selRisk)}`}>{selRisk} heat</span>
            <span className="subtle-meta">{selectedCell.footfall_label}</span>
          </div>

          <p className="drawer-why">{selectedCell.why_hot}</p>

          <div className="drawer-metrics">
            <div>
              <div className="dm-label">Temp</div>
              <div className="dm-val">{selTemp.toFixed(1)}°C</div>
            </div>
            <div>
              <div className="dm-label">Anomaly</div>
              <div className="dm-val">
                {selDelta >= 0 ? '+' : ''}
                {selDelta.toFixed(2)}°
              </div>
            </div>
            <div>
              <div className="dm-label">Elevation</div>
              <div className="dm-val">{selectedCell.elevation_m}m</div>
            </div>
          </div>

          <div className="drawer-actions">
            <button
              type="button"
              className={`drawer-action-btn ${selApplied === 'tree' ? 'is-applied' : ''}`}
              onClick={() => onToggleIntervention('tree')}
              disabled={busy}
            >
              <span className="drawer-action-left"><Trees size={14} /> Plant street trees</span>
              <span className="drawer-action-meta">-{selectedCell.cooling_potential.tree.toFixed(1)}°C · ₹12k</span>
            </button>
            <button
              type="button"
              className={`drawer-action-btn ${selApplied === 'cool_roof' ? 'is-applied' : ''}`}
              onClick={() => onToggleIntervention('cool_roof')}
              disabled={busy}
            >
              <span className="drawer-action-left"><Building2 size={14} /> Apply cool roof</span>
              <span className="drawer-action-meta">-{selectedCell.cooling_potential.cool_roof.toFixed(1)}°C · ₹18k</span>
            </button>
            <button
              type="button"
              className={`drawer-action-btn ${selApplied === 'pocket_park' ? 'is-applied' : ''}`}
              onClick={() => onToggleIntervention('pocket_park')}
              disabled={busy}
            >
              <span className="drawer-action-left"><Leaf size={14} /> Build pocket park</span>
              <span className="drawer-action-meta">-{selectedCell.cooling_potential.pocket_park.toFixed(1)}°C · ₹35k</span>
            </button>
          </div>
        </aside>
      )}

      <div className="map-legend">
        <div className="legend-head">
          <span>{legendTitle}</span>
          <span className="legend-sub">150m grid</span>
        </div>
        <div className={`legend-ramp ${rampClass}`} />
        <div className="legend-ticks">
          <span>{lowLbl}</span>
          <span>{highLbl}</span>
        </div>
        <div className="legend-pins">
          <span className="legend-pin-item">
            <span className="legend-icon-dot is-tree"><Trees size={10} /></span> Trees
          </span>
          <span className="legend-pin-item">
            <span className="legend-icon-dot is-roof"><Building2 size={10} /></span> Roof
          </span>
          <span className="legend-pin-item">
            <span className="legend-icon-dot is-park"><Leaf size={10} /></span> Park
          </span>
        </div>
      </div>
    </>
  );
}
