import { useEffect, useRef } from 'react';
import L from 'leaflet';
import { Columns2, Eye, Pause, Play, X } from 'lucide-react';
import { formatPrimaryImpact, getActiveMode, INTERVENTION_META, MODE_CONFIG } from '../modeConfig';
import Canyon3DView from './Canyon3DView';
import InterventionIcon from './InterventionIcon';
import type {
  BasemapId,
  CellAfterState,
  GridCell,
  InterventionKind,
  LayerId,
  RouteResponse,
} from '../types';

interface ThermalMapProps {
  center: { lat: number; lon: number };
  bbox: { south: number; north: number; west: number; east: number };
  cityId: string;
  cells: GridCell[];
  afterStates: Record<string, CellAfterState> | null;
  placements: Record<string, InterventionKind>;
  layer: LayerId;
  onChangeLayer: (layer: LayerId) => void;
  basemap: BasemapId;
  onChangeBasemap: (basemap: BasemapId) => void;
  viewMode: '2d' | '3d';
  onChangeViewMode: (m: '2d' | '3d') => void;
  theme: 'dark' | 'light';
  compareMode: 'after' | 'before' | 'split';
  onChangeCompareMode: (mode: 'after' | 'before' | 'split') => void;
  route: RouteResponse | null;
  selectedCell: GridCell | null;
  drawerOpen: boolean;
  onCloseDrawer: () => void;
  focusToken: number;
  onSelectCell: (cellId: string) => void;
  onToggleIntervention: (kind: InterventionKind) => void;
  busy: boolean;
  ambientTempC: number;
  costMap: Record<InterventionKind, number>;
  hour: number;
  isPlaying: boolean;
  onTogglePlay: () => void;
  onChangeHour: (h: number) => void;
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
  forceBaseline: boolean,
): { color: string; opacity: number } {
  const effectiveDelta = !forceBaseline && after ? after.delta_t_c : cell.delta_t_c;
  const effectiveFlood = !forceBaseline && after?.flood_risk_score !== undefined ? after.flood_risk_score : cell.flood_risk_score;
  const effectiveCombined = !forceBaseline && after?.combined_hazard_score !== undefined ? after.combined_hazard_score : cell.combined_hazard_score;
  const effectiveNdvi = !forceBaseline && after?.ndvi_proxy !== undefined ? after.ndvi_proxy : cell.ndvi_proxy;
  const effectiveHi = !forceBaseline && after?.heat_index_c !== undefined ? after.heat_index_c : cell.heat_index_c;
  const span = Math.max(0.5, maxDelta - minDelta);

  if (layer === 'flood') {
    const f = Math.max(0, Math.min(1, effectiveFlood / 100));
    return {
      color: f < 0.5 ? lerpColor('#10b981', '#38bdf8', f * 2) : lerpColor('#38bdf8', '#1d4ed8', (f - 0.5) * 2),
      opacity: 0.56,
    };
  }
  if (layer === 'combined') {
    return {
      color: thermalColor(Math.max(0, Math.min(1, effectiveCombined / 100))),
      opacity: 0.56,
    };
  }
  if (layer === 'ndvi') {
    const n = Math.max(0, Math.min(1, (effectiveNdvi + 0.1) / 0.9));
    return {
      color: n < 0.45 ? lerpColor('#8e4a38', '#eab308', n / 0.45) : lerpColor('#eab308', '#15803d', (n - 0.45) / 0.55),
      opacity: 0.54,
    };
  }
  if (layer === 'health') {
    if (effectiveHi >= 48) return { color: '#be123c', opacity: 0.62 };
    if (effectiveHi >= 41) return { color: '#ea580c', opacity: 0.54 };
    if (effectiveHi >= 33) return { color: '#eab308', opacity: 0.46 };
    return { color: '#059669', opacity: 0.42 };
  }
  if (layer === 'green') {
    return {
      color:
        cell.green_cover < 0.5
          ? lerpColor('#1e293b', '#10b981', cell.green_cover * 2)
          : lerpColor('#10b981', '#6ee7b7', (cell.green_cover - 0.5) * 2),
      opacity: 0.52,
    };
  }
  if (layer === 'building') {
    return {
      color:
        cell.road_impervious < 0.5
          ? lerpColor('#1e293b', '#f59e0b', cell.road_impervious * 2)
          : lerpColor('#f59e0b', '#ef4444', (cell.road_impervious - 0.5) * 2),
      opacity: 0.52,
    };
  }
  if (layer === 'plan' && !forceBaseline) {
    if (after?.intervention && INTERVENTION_META[after.intervention]) {
      return { color: INTERVENTION_META[after.intervention].hex, opacity: 0.64 };
    }
    if (after && (after.cooling_applied_c > 0.05 || (after.flood_drop_pts ?? 0) > 1.0 || (after.ndvi_gain ?? 0) > 0.01)) {
      return { color: '#6ee7b7', opacity: 0.36 };
    }
    return { color: thermalColor((effectiveDelta - minDelta) / span), opacity: 0.24 };
  }

  return {
    color: thermalColor((effectiveDelta - minDelta) / span),
    opacity: 0.46,
  };
}

const CP_LABELS: Array<{ label: string; lat: number; lon: number }> = [
  { label: 'Central Park', lat: 28.6328, lon: 77.2197 },
  { label: 'Rajiv Chowk', lat: 28.6305, lon: 77.2162 },
  { label: 'Barakhamba Rd', lat: 28.6296, lon: 77.2255 },
  { label: 'Janpath Market', lat: 28.6267, lon: 77.2188 },
  { label: 'Jantar Mantar', lat: 28.6271, lon: 77.2145 },
  { label: 'Minto Road', lat: 28.6395, lon: 77.222 },
  { label: 'Paharganj', lat: 28.6408, lon: 77.2072 },
];

function riskClass(level: string): string {
  const k = level.toLowerCase();
  if (k === 'severe' || k === 'critical' || k === 'emergency') return 'is-extreme';
  if (k === 'danger') return 'is-high';
  if (k === 'low' || k === 'safe') return 'is-mild';
  return `is-${k}`;
}

export default function ThermalMap({
  center,
  bbox,
  cityId,
  cells,
  afterStates,
  placements,
  layer,
  onChangeLayer,
  basemap,
  onChangeBasemap,
  viewMode,
  onChangeViewMode,
  theme,
  compareMode,
  onChangeCompareMode,
  route,
  selectedCell,
  drawerOpen,
  onCloseDrawer,
  focusToken,
  onSelectCell,
  onToggleIntervention,
  busy,
  ambientTempC,
  costMap,
  hour,
  isPlaying,
  onTogglePlay,
  onChangeHour,
}: ThermalMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const tileGroupRef = useRef<L.LayerGroup | null>(null);
  const baseGridRef = useRef<L.LayerGroup | null>(null);
  const coolGridRef = useRef<L.LayerGroup | null>(null);
  const routeGroupRef = useRef<L.LayerGroup | null>(null);
  const landmarkGroupRef = useRef<L.LayerGroup | null>(null);
  const wipeHandleRef = useRef<HTMLDivElement | null>(null);
  const splitPctRef = useRef<number>(52);
  const draggingRef = useRef<boolean>(false);

  const hasPlan = Boolean(afterStates && Object.keys(placements).length > 0);
  const isSplit = compareMode === 'split' && hasPlan;
  const activeMode = getActiveMode(layer);
  const modeCfg = MODE_CONFIG[activeMode];

  const applyClip = (pct: number) => {
    splitPctRef.current = Math.max(12, Math.min(88, pct));
    if (wipeHandleRef.current) {
      wipeHandleRef.current.style.left = `${splitPctRef.current}%`;
    }
    const map = mapRef.current;
    if (!map) return;
    const cooledPane = map.getPane('cooledPane');
    if (cooledPane) {
      cooledPane.style.clipPath = isSplit ? `inset(0 0 0 ${splitPctRef.current}%)` : 'none';
    }
  };

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, { zoomControl: true, minZoom: 12, maxZoom: 18 });
    const coolPane = map.createPane('cooledPane');
    coolPane.style.zIndex = '410';
    const routePane = map.createPane('routePane');
    routePane.style.zIndex = '440';

    tileGroupRef.current = L.layerGroup().addTo(map);
    baseGridRef.current = L.layerGroup().addTo(map);
    coolGridRef.current = L.layerGroup().addTo(map);
    routeGroupRef.current = L.layerGroup().addTo(map);
    landmarkGroupRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    const onMoveOrZoom = () => applyClip(splitPctRef.current);
    map.on('move zoom', onMoveOrZoom);

    return () => {
      map.off('move zoom', onMoveOrZoom);
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (viewMode !== '2d' || !mapRef.current) return;
    const t = window.setTimeout(() => {
      mapRef.current?.invalidateSize();
    }, 60);
    return () => window.clearTimeout(t);
  }, [viewMode]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const bounds = L.latLngBounds([bbox.south, bbox.west], [bbox.north, bbox.east]);
    map.fitBounds(bounds, { paddingTopLeft: [370, 42], paddingBottomRight: [40, 62] });

    const lmGroup = landmarkGroupRef.current;
    if (lmGroup) {
      lmGroup.clearLayers();
      if (cityId === 'cp_delhi') {
        for (const lm of CP_LABELS) {
          const icon = L.divIcon({
            className: '',
            html: `<span class="cp-landmark-tag">${lm.label}</span>`,
            iconSize: [0, 0],
            iconAnchor: [38, 10],
          });
          L.marker([lm.lat, lm.lon], { icon, interactive: false, zIndexOffset: 200 }).addTo(lmGroup);
        }
      }
    }
  }, [cityId, bbox.east, bbox.north, bbox.south, bbox.west]);

  useEffect(() => {
    const group = tileGroupRef.current;
    if (!group) return;
    group.clearLayers();
    const cartoKey = import.meta.env.VITE_CARTO_API_KEY as string | undefined;

    if (basemap === 'satellite') {
      L.tileLayer(
        'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
        { attribution: 'Imagery &copy; Esri, Maxar, Earthstar', maxZoom: 18 },
      ).addTo(group);
      return;
    }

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

    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 19,
    }).addTo(group);
  }, [basemap, theme]);

  useEffect(() => {
    applyClip(splitPctRef.current);
  }, [isSplit]);

  useEffect(() => {
    const onMove = (e: PointerEvent) => {
      if (!draggingRef.current || !containerRef.current) return;
      const rect = containerRef.current.getBoundingClientRect();
      const pct = ((e.clientX - rect.left) / rect.width) * 100;
      applyClip(pct);
    };
    const onUp = () => {
      draggingRef.current = false;
    };
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
    return () => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
    };
  }, [isSplit]);

  useEffect(() => {
    if (!focusToken || !selectedCell || !mapRef.current) return;
    mapRef.current.flyTo([selectedCell.lat, selectedCell.lon], Math.max(mapRef.current.getZoom(), 15), {
      duration: 0.55,
    });
  }, [focusToken, selectedCell]);

  useEffect(() => {
    const baseGroup = baseGridRef.current;
    const coolGroup = coolGridRef.current;
    if (!baseGroup || !coolGroup || cells.length === 0) return;
    baseGroup.clearLayers();
    coolGroup.clearLayers();

    const deltas = cells.map((c) => c.delta_t_c);
    const minDelta = Math.min(...deltas);
    const maxDelta = Math.max(...deltas);
    const hotspotIds = new Set(
      [...cells]
        .sort((a, b) =>
          layer === 'flood'
            ? b.flood_risk_score - a.flood_risk_score
            : layer === 'combined'
              ? b.combined_hazard_score - a.combined_hazard_score
              : b.risk_score - a.risk_score,
        )
        .slice(0, 3)
        .map((c) => c.id),
    );
    const showingBefore = compareMode === 'before';

    for (const cell of cells) {
      const after = afterStates ? afterStates[cell.id] : undefined;
      const isSelected = selectedCell?.id === cell.id && drawerOpen;
      const appliedKind = !showingBefore ? placements[cell.id] : undefined;

      if (showingBefore || isSplit) {
        const bf = getCellFill(cell, after, layer === 'plan' ? 'temp' : layer, minDelta, maxDelta, true);
        L.rectangle(cell.bounds, {
          fillColor: bf.color,
          fillOpacity: bf.opacity,
          color: isSelected ? '#17201d' : '#ffffff',
          weight: isSelected ? 2.4 : 0.3,
          opacity: isSelected ? 1 : 0.25,
          interactive: showingBefore,
        })
          .on('click', () => onSelectCell(cell.id))
          .addTo(baseGroup);
      }

      if (!showingBefore) {
        const cf = getCellFill(cell, after, layer, minDelta, maxDelta, false);
        const rect = L.rectangle(cell.bounds, {
          pane: isSplit ? 'cooledPane' : undefined,
          fillColor: cf.color,
          fillOpacity: isSelected ? Math.min(0.84, cf.opacity + 0.24) : cf.opacity,
          color: isSelected ? '#ffffff' : appliedKind ? '#0a3c33' : '#ffffff',
          weight: isSelected ? 2.4 : appliedKind ? 1.4 : 0.32,
          opacity: isSelected ? 1 : appliedKind ? 0.9 : 0.28,
        });

        const effTemp = after ? after.predicted_temp_c : cell.predicted_temp_c;
        const effDelta = after ? after.delta_t_c : cell.delta_t_c;
        const effFlood = after?.flood_risk_score ?? cell.flood_risk_score;
        const effFloodLvl = after?.flood_risk_level ?? cell.flood_risk_level;
        const effNdvi = after?.ndvi_proxy ?? cell.ndvi_proxy;
        const effHi = after?.heat_index_c ?? cell.heat_index_c;
        const effComb = after?.combined_hazard_score ?? cell.combined_hazard_score;
        const appliedLabel = appliedKind ? INTERVENTION_META[appliedKind]?.label ?? appliedKind : '';

        let detailLine = `${effTemp.toFixed(1)} °C (${effDelta >= 0 ? '+' : ''}${effDelta.toFixed(2)}°) · Paved ${(cell.road_impervious * 100).toFixed(0)}%`;
        if (layer === 'flood') {
          detailLine = `Flood ${effFlood.toFixed(0)}/100 (${effFloodLvl}) · Sink ${cell.sink_depth_m}m`;
        } else if (layer === 'combined') {
          detailLine = `Combined ${effComb.toFixed(0)}/100 · ${effTemp.toFixed(1)}°C / Flood ${effFlood.toFixed(0)}`;
        } else if (layer === 'health') {
          detailLine = `Feels like ${effHi.toFixed(1)}°C · ${cell.footfall_label}`;
        } else if (layer === 'ndvi') {
          detailLine = `NDVI ${effNdvi.toFixed(2)} · Green ${(cell.green_cover * 100).toFixed(0)}%`;
        }

        const actionLine = appliedLabel ? `<br/><strong>Planned:</strong> ${appliedLabel}` : '';
        rect.bindTooltip(`<strong>${cell.zone_name}</strong><br/>${detailLine}${actionLine}`, {
          className: 'eco-tooltip',
          sticky: true,
          direction: 'top',
        });
        rect.on('click', () => onSelectCell(cell.id));
        rect.addTo(coolGroup);

        if (appliedKind && INTERVENTION_META[appliedKind]) {
          const meta = INTERVENTION_META[appliedKind];
          const icon = L.divIcon({
            className: '',
            html: `<div class="eco-pin ${meta.colorClass}">${meta.pinSvg}</div>`,
            iconSize: [25, 25],
            iconAnchor: [12, 12],
          });
          L.marker([cell.lat, cell.lon], {
            icon,
            interactive: false,
            pane: isSplit ? 'cooledPane' : undefined,
          }).addTo(coolGroup);
        } else if (hotspotIds.has(cell.id) && (layer === 'temp' || layer === 'flood' || layer === 'combined' || layer === 'health')) {
          const pinIcon = L.divIcon({
            className: '',
            html: '<div class="hotspot-marker" title="Top priority cell"></div>',
            iconSize: [10, 10],
            iconAnchor: [5, 5],
          });
          L.marker([cell.lat, cell.lon], { icon: pinIcon, interactive: false }).addTo(coolGroup);
        }
      }
    }
    applyClip(splitPctRef.current);
  }, [cells, afterStates, placements, layer, selectedCell, drawerOpen, onSelectCell, compareMode, isSplit]);

  useEffect(() => {
    const group = routeGroupRef.current;
    if (!group) return;
    group.clearLayers();
    if (!route) return;

    L.polyline(route.fastest.coords, {
      pane: 'routePane',
      color: '#f97316',
      weight: 4,
      dashArray: '7 7',
      opacity: 0.9,
    })
      .bindTooltip(`Fastest Path: ${route.fastest.distance_m}m · ${route.fastest.avg_temp_c}°C avg`, {
        className: 'eco-tooltip',
      })
      .addTo(group);

    L.polyline(route.coolest.coords, {
      pane: 'routePane',
      color: '#10b981',
      weight: 5,
      opacity: 0.96,
    })
      .bindTooltip(`Cool-Walk Path: ${route.coolest.distance_m}m · ${route.coolest.avg_temp_c}°C avg`, {
        className: 'eco-tooltip',
      })
      .addTo(group);

    const sCoord = route.fastest.coords[0];
    const eCoord = route.fastest.coords[route.fastest.coords.length - 1];
    if (sCoord) {
      L.circleMarker(sCoord, { pane: 'routePane', radius: 7, fillColor: '#10b981', color: '#fff', weight: 2, fillOpacity: 1 }).addTo(group);
    }
    if (eCoord) {
      L.circleMarker(eCoord, { pane: 'routePane', radius: 7, fillColor: '#f43f5e', color: '#fff', weight: 2, fillOpacity: 1 }).addTo(group);
    }
  }, [route]);

  const temps = cells.map((c) => c.predicted_temp_c);
  const minTemp = temps.length ? Math.min(...temps) : ambientTempC;
  const maxTemp = temps.length ? Math.max(...temps) : ambientTempC;

  const selAfter = selectedCell && compareMode !== 'before' && afterStates ? afterStates[selectedCell.id] : undefined;
  const selTemp = selAfter ? selAfter.predicted_temp_c : selectedCell?.predicted_temp_c ?? 0;
  const selRisk = selAfter ? selAfter.risk_level : selectedCell?.risk_level ?? 'Cool';
  const selFloodScore = selAfter?.flood_risk_score ?? selectedCell?.flood_risk_score ?? 0;
  const selFloodLevel = selAfter?.flood_risk_level ?? selectedCell?.flood_risk_level ?? 'Low';
  const selCombined = selAfter?.combined_hazard_score ?? selectedCell?.combined_hazard_score ?? 0;
  const selHi = selAfter?.heat_index_c ?? selectedCell?.heat_index_c ?? 0;
  const selNdvi = selAfter?.ndvi_proxy ?? selectedCell?.ndvi_proxy ?? 0;
  const selApplied = selectedCell ? placements[selectedCell.id] : undefined;

  const drawerKinds = modeCfg.kinds;
  const appliedOutsideMode = Boolean(selApplied && !drawerKinds.includes(selApplied));

  const legendPins: InterventionKind[] =
    layer === 'plan'
      ? (Array.from(new Set(Object.values(placements))).slice(0, 4) as InterventionKind[])
      : modeCfg.kinds;

  const lowLbl = layer === 'temp' || layer === 'plan' ? `${minTemp.toFixed(0)}°C` : modeCfg.lowLabel;
  const highLbl = layer === 'temp' || layer === 'plan' ? `${maxTemp.toFixed(0)}°C` : modeCfg.highLabel;

  const selBadgeText =
    layer === 'flood'
      ? `${selFloodLevel} flood`
      : layer === 'combined'
        ? `${selCombined.toFixed(0)}/100 hazard`
        : layer === 'health'
          ? `HI ${selHi.toFixed(1)}°C`
          : layer === 'ndvi'
            ? `NDVI ${selNdvi.toFixed(2)}`
            : `${selRisk} heat`;

  return (
    <>
      <div className={viewMode === '3d' ? 'map-canvas is-hidden' : 'map-canvas'}>
        <div ref={containerRef} className="map-canvas" />
      </div>
      {viewMode === '3d' && (
        <Canyon3DView
          center={center}
          cells={cells}
          afterStates={afterStates}
          placements={placements}
          route={route}
          layer={layer}
          hour={hour}
          theme={theme}
          selectedCellId={selectedCell?.id ?? null}
          onSelectCell={onSelectCell}
        />
      )}

      {isSplit && viewMode === '2d' && (
        <>
          <span className="wipe-tag is-left">Baseline</span>
          <span className="wipe-tag is-right">After Plan</span>
          <div
            ref={wipeHandleRef}
            className="wipe-handle"
            role="slider"
            aria-label="Drag to compare before and after plan"
            aria-valuemin={12}
            aria-valuemax={88}
            aria-valuenow={Math.round(splitPctRef.current)}
            tabIndex={0}
            onPointerDown={(e) => {
              e.preventDefault();
              draggingRef.current = true;
            }}
          >
            <div className="wipe-knob">↔</div>
          </div>
        </>
      )}

      <div className="map-controls-top">
        {hasPlan && (
          <div className="float-bar" aria-label="Compare before and after">
            <button
              type="button"
              className={`float-pill is-compare ${compareMode === 'before' ? 'is-active' : ''}`}
              onClick={() => onChangeCompareMode('before')}
            >
              <Eye size={12} /> Before
            </button>
            <button
              type="button"
              className={`float-pill is-compare ${compareMode === 'split' ? 'is-active' : ''}`}
              onClick={() => onChangeCompareMode('split')}
            >
              <Columns2 size={12} /> Wipe
            </button>
            <button
              type="button"
              className={`float-pill is-compare ${compareMode === 'after' ? 'is-active' : ''}`}
              onClick={() => onChangeCompareMode('after')}
            >
              After
            </button>
          </div>
        )}
        <div className="float-bar" role="tablist" aria-label="Map layers">
          {(
            [
              ['temp', 'Heat'],
              ['flood', 'Flood'],
              ['combined', 'Heat+Flood'],
              ['health', 'Health'],
              ['ndvi', 'NDVI'],
              ['plan', 'Plan'],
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
        <div className="float-bar" aria-label="2D or 3D view">
          <button type="button" className={`float-pill ${viewMode === '2d' ? 'is-active' : ''}`} onClick={() => onChangeViewMode('2d')}>
            2D
          </button>
          <button type="button" className={`float-pill ${viewMode === '3d' ? 'is-active' : ''}`} onClick={() => onChangeViewMode('3d')}>
            3D
          </button>
        </div>
        <div className="float-bar" aria-label="Basemap style">
          <button type="button" className={`float-pill ${basemap === 'atlas' ? 'is-active' : ''}`} onClick={() => onChangeBasemap('atlas')}>
            Atlas
          </button>
          <button type="button" className={`float-pill ${basemap === 'streets' ? 'is-active' : ''}`} onClick={() => onChangeBasemap('streets')}>
            Streets
          </button>
          <button type="button" className={`float-pill ${basemap === 'satellite' ? 'is-active' : ''}`} onClick={() => onChangeBasemap('satellite')}>
            Satellite
          </button>
        </div>
      </div>

      <div className="timelapse-dock" aria-label="24-hour thermal time-lapse">
        <button type="button" className="play-btn" onClick={onTogglePlay} aria-label={isPlaying ? 'Pause time-lapse' : 'Play 24-hour time-lapse'}>
          {isPlaying ? <Pause size={14} /> : <Play size={14} />}
        </button>
        <input
          type="range"
          className="timelapse-slider"
          min={0}
          max={23}
          step={1}
          value={hour}
          aria-label="Hour of day"
          onChange={(e) => onChangeHour(Number(e.target.value))}
        />
        <span className="timelapse-readout">{String(hour).padStart(2, '0')}:00</span>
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
            <span className={`risk-badge ${riskClass(layer === 'flood' ? selFloodLevel : selRisk)}`}>{selBadgeText}</span>
            <span className="subtle-meta">{selectedCell.footfall_label} · NDVI {selNdvi.toFixed(2)}</span>
          </div>

          <p className="drawer-why">{selectedCell.why_hot}</p>
          <div className="flood-line">
            Flood: <strong>{selFloodLevel}</strong> ({selFloodScore.toFixed(0)}/100) · Sink {selectedCell.sink_depth_m}m · Combined {selCombined.toFixed(0)}/100
          </div>

          <div className="drawer-metrics">
            <div>
              <div className="dm-label">Temp</div>
              <div className="dm-val">{selTemp.toFixed(1)}°C</div>
            </div>
            <div>
              <div className="dm-label">Heat Index</div>
              <div className="dm-val">{selHi.toFixed(1)}°C</div>
            </div>
            <div>
              <div className="dm-label">Elevation</div>
              <div className="dm-val">{selectedCell.elevation_m}m</div>
            </div>
          </div>

          <div className="drawer-actions">
            <div className="subtle-meta">{modeCfg.label} mode actions</div>
            {drawerKinds.map((kind) => {
              const meta = INTERVENTION_META[kind];
              const isApplied = selApplied === kind;
              return (
                <button
                  key={kind}
                  type="button"
                  className={`drawer-action-btn ${isApplied ? 'is-applied' : ''}`}
                  onClick={() => onToggleIntervention(kind)}
                  disabled={busy}
                >
                  <span className="drawer-action-left">
                    <InterventionIcon kind={kind} size={14} /> {meta.actionVerb}
                  </span>
                  <span className="drawer-action-meta">
                    {formatPrimaryImpact(selectedCell, kind)} · ₹{((costMap[kind] ?? meta.defaultCost) / 1000).toFixed(0)}k
                  </span>
                </button>
              );
            })}
            {appliedOutsideMode && selApplied && (
              <button
                type="button"
                className="drawer-action-btn is-applied"
                onClick={() => onToggleIntervention(selApplied)}
                disabled={busy}
              >
                <span className="drawer-action-left">
                  <InterventionIcon kind={selApplied} size={14} /> Remove {INTERVENTION_META[selApplied]?.shortLabel}
                </span>
                <span className="drawer-action-meta">{MODE_CONFIG[INTERVENTION_META[selApplied].mode].label}</span>
              </button>
            )}
          </div>
        </aside>
      )}

      <div className="map-legend">
        <div className="legend-head">
          <span>{layer === 'plan' ? 'Active Plan' : modeCfg.legendTitle}</span>
          <span className="legend-sub">150m grid</span>
        </div>
        <div className={`legend-ramp ${layer === 'plan' ? 'is-thermal' : modeCfg.rampClass}`} />
        <div className="legend-ticks">
          <span>{lowLbl}</span>
          <span>{highLbl}</span>
        </div>
        {legendPins.length > 0 && (
          <div className="legend-pins">
            {legendPins.map((kind) => {
              const meta = INTERVENTION_META[kind];
              return (
                <span key={kind} className="legend-pin-item">
                  <span className={`legend-icon-dot ${meta.colorClass}`}>
                    <InterventionIcon kind={kind} size={10} />
                  </span>
                  {meta.shortLabel}
                </span>
              );
            })}
          </div>
        )}
      </div>
    </>
  );
}
