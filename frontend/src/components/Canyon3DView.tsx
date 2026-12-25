import { useEffect, useRef, useState } from 'react';
import * as maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import { Compass, RotateCw } from 'lucide-react';
import { INTERVENTION_META } from '../modeConfig';
import type { CellAfterState, GridCell, InterventionKind, LayerId, RouteResponse } from '../types';

interface Canyon3DViewProps {
  center: { lat: number; lon: number };
  cells: GridCell[];
  afterStates: Record<string, CellAfterState> | null;
  placements: Record<string, InterventionKind>;
  route: RouteResponse | null;
  layer: LayerId;
  hour: number;
  theme: 'dark' | 'light';
  selectedCellId: string | null;
  onSelectCell: (cellId: string) => void;
}

function lerpHex(a: string, b: string, t: number): string {
  const c = Math.max(0, Math.min(1, t));
  const ah = parseInt(a.slice(1), 16);
  const bh = parseInt(b.slice(1), 16);
  const ar = (ah >> 16) & 255, ag = (ah >> 8) & 255, ab = ah & 255;
  const br = (bh >> 16) & 255, bg = (bh >> 8) & 255, bb = bh & 255;
  const rr = Math.round(ar + (br - ar) * c);
  const rg = Math.round(ag + (bg - ag) * c);
  const rb = Math.round(ab + (bb - ab) * c);
  return `#${((1 << 24) + (rr << 16) + (rg << 8) + rb).toString(16).slice(1)}`;
}

function thermalColor(norm: number): string {
  const t = Math.max(0, Math.min(1, norm));
  if (t < 0.26) return lerpHex('#06b6d4', '#34d399', t / 0.26);
  if (t < 0.52) return lerpHex('#34d399', '#facc15', (t - 0.26) / 0.26);
  if (t < 0.78) return lerpHex('#facc15', '#f97316', (t - 0.52) / 0.26);
  return lerpHex('#f97316', '#f43f5e', (t - 0.78) / 0.22);
}

function buildGridGeoJson(
  cells: GridCell[],
  afterStates: Record<string, CellAfterState> | null,
  placements: Record<string, InterventionKind>,
  layer: LayerId,
): GeoJSON.FeatureCollection<GeoJSON.Polygon> {
  const deltas = cells.map((c) => c.delta_t_c);
  const minD = Math.min(...deltas);
  const spanD = Math.max(0.5, Math.max(...deltas) - minD);

  return {
    type: 'FeatureCollection',
    features: cells.map((c) => {
      const after = afterStates ? afterStates[c.id] : undefined;
      const effD = after ? after.delta_t_c : c.delta_t_c;
      const applied = placements[c.id];
      let color = thermalColor((effD - minD) / spanD);
      let opacity = 0.42;

      if (layer === 'flood') {
        const fv = after?.flood_risk_score ?? c.flood_risk_score;
        const f = Math.max(0, Math.min(1, fv / 100));
        color = f < 0.5 ? lerpHex('#10b981', '#38bdf8', f * 2) : lerpHex('#38bdf8', '#1d4ed8', (f - 0.5) * 2);
        opacity = 0.5;
      } else if (layer === 'combined') {
        const cv = after?.combined_hazard_score ?? c.combined_hazard_score;
        color = thermalColor(Math.max(0, Math.min(1, cv / 100)));
        opacity = 0.5;
      } else if (layer === 'health') {
        const hi = after?.heat_index_c ?? c.heat_index_c;
        color = hi >= 48 ? '#be123c' : hi >= 41 ? '#ea580c' : hi >= 33 ? '#eab308' : '#059669';
        opacity = 0.5;
      } else if (layer === 'ndvi' || layer === 'green') {
        const nv = after?.ndvi_proxy ?? c.ndvi_proxy;
        color = lerpHex('#8e4a38', '#15803d', Math.max(0, Math.min(1, (nv + 0.1) / 0.9)));
        opacity = 0.48;
      } else if (layer === 'plan') {
        if (applied && INTERVENTION_META[applied]) {
          color = INTERVENTION_META[applied].hex;
          opacity = 0.65;
        } else {
          opacity = 0.2;
        }
      }

      const [[south, west], [north, east]] = c.bounds;
      return {
        type: 'Feature',
        properties: { id: c.id, color, opacity },
        geometry: {
          type: 'Polygon',
          coordinates: [[[west, south], [east, south], [east, north], [west, north], [west, south]]],
        },
      };
    }),
  };
}

function buildRouteGeoJson(coords: Array<[number, number]> | undefined): GeoJSON.FeatureCollection<GeoJSON.LineString> {
  if (!coords || coords.length < 2) {
    return { type: 'FeatureCollection', features: [] };
  }
  return {
    type: 'FeatureCollection',
    features: [
      {
        type: 'Feature',
        properties: {},
        geometry: {
          type: 'LineString',
          coordinates: coords.map(([lat, lon]) => [lon, lat]),
        },
      },
    ],
  };
}

export default function Canyon3DView({
  center,
  cells,
  afterStates,
  placements,
  route,
  layer,
  hour,
  theme,
  selectedCellId,
  onSelectCell,
}: Canyon3DViewProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const markersRef = useRef<maplibregl.Marker[]>([]);
  const orbitRafRef = useRef<number | null>(null);
  const isOrbitingRef = useRef<boolean>(false);
  const [statusMsg, setStatusMsg] = useState<string>('Loading 3D city tiles...');
  const [hasError, setHasError] = useState<boolean>(false);
  const dataRef = useRef({ cells, afterStates, placements, route, layer, selectedCellId });
  dataRef.current = { cells, afterStates, placements, route, layer, selectedCellId };

  const syncOverlays = (map: maplibregl.Map) => {
    const { cells: curCells, afterStates: curAfter, placements: curPl, route: curRoute, layer: curLayer } = dataRef.current;

    const gridSrc = map.getSource('ecopulse-grid') as maplibregl.GeoJSONSource | undefined;
    if (gridSrc) gridSrc.setData(buildGridGeoJson(curCells, curAfter, curPl, curLayer));

    const fastSrc = map.getSource('ecopulse-route-fast') as maplibregl.GeoJSONSource | undefined;
    if (fastSrc) fastSrc.setData(buildRouteGeoJson(curRoute?.fastest.coords));

    const coolSrc = map.getSource('ecopulse-route-cool') as maplibregl.GeoJSONSource | undefined;
    if (coolSrc) coolSrc.setData(buildRouteGeoJson(curRoute?.coolest.coords));

    // Refresh HTML pins for placed interventions + route endpoints
    for (const m of markersRef.current) m.remove();
    markersRef.current = [];
    const byId = new Map(curCells.map((c) => [c.id, c]));
    for (const [cid, kind] of Object.entries(curPl).slice(0, 60)) {
      const cell = byId.get(cid);
      if (!cell) continue;
      const meta = INTERVENTION_META[kind];
      const el = document.createElement('div');
      el.className = `ml-pin ${meta?.colorClass ?? 'is-tree'}`;
      el.title = `${cell.zone_name} - ${meta?.label ?? kind.replace('_', ' ')}`;
      markersRef.current.push(new maplibregl.Marker({ element: el }).setLngLat([cell.lon, cell.lat]).addTo(map));
    }
    if (curRoute?.fastest.coords.length) {
      const s = curRoute.fastest.coords[0];
      const e = curRoute.fastest.coords[curRoute.fastest.coords.length - 1];
      const sEl = document.createElement('div');
      sEl.className = 'ml-endpoint is-start';
      const eEl = document.createElement('div');
      eEl.className = 'ml-endpoint is-end';
      markersRef.current.push(
        new maplibregl.Marker({ element: sEl }).setLngLat([s[1], s[0]]).addTo(map),
        new maplibregl.Marker({ element: eEl }).setLngLat([e[1], e[0]]).addTo(map),
      );
    }
  };

  useEffect(() => {
    if (!containerRef.current) return;
    setHasError(false);
    setStatusMsg('Loading 3D city tiles...');

    const styleUrl = 'https://tiles.openfreemap.org/styles/liberty';
    let map: maplibregl.Map;
    try {
      map = new maplibregl.Map({
        container: containerRef.current,
        style: styleUrl,
        center: [center.lon, center.lat],
        zoom: 15.0,
        pitch: 56,
        bearing: -22,
        canvasContextAttributes: { antialias: true },
      });
    } catch (err) {
      setHasError(true);
      setStatusMsg(err instanceof Error ? `WebGL 3D init failed: ${err.message}` : 'WebGL 3D is unavailable in this browser.');
      return;
    }

    map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'bottom-left');
    mapRef.current = map;

    const resizeTimer = window.setTimeout(() => map.resize(), 180);

    map.on('error', (e) => {
      const msg = e?.error?.message || '';
      if (msg && !msg.includes('signal is aborted')) {
        setHasError(true);
        setStatusMsg(`3D map warning: ${msg.slice(0, 110)}`);
      }
    });

    map.on('load', () => {
      setStatusMsg('');
      const { cells: c0, afterStates: a0, placements: p0, route: r0, layer: l0 } = dataRef.current;

      // Locate first symbol layer so heat overlay drapes naturally beneath street names
      const labelLayer = map
        .getStyle()
        .layers.find((ly: maplibregl.LayerSpecification) => ly.type === 'symbol' && ly.layout && 'text-field' in ly.layout)?.id;

      try {
        map.addSource('ecopulse-grid', { type: 'geojson', data: buildGridGeoJson(c0, a0, p0, l0) });
        map.addLayer(
          {
            id: 'ecopulse-grid-fill',
            type: 'fill',
            source: 'ecopulse-grid',
            paint: {
              'fill-color': ['get', 'color'],
              'fill-opacity': ['get', 'opacity'],
            },
          },
          labelLayer,
        );

        // Restyle native OpenFreeMap building-3d layer if present, else add one
        if (map.getLayer('building-3d')) {
          map.setPaintProperty('building-3d', 'fill-extrusion-color', theme === 'dark' ? '#3b4a5e' : '#dbe3ec');
          map.setPaintProperty('building-3d', 'fill-extrusion-opacity', 0.85);
        } else if (map.getSource('openmaptiles')) {
          map.addLayer(
            {
              id: 'ecopulse-3d-buildings',
              source: 'openmaptiles',
              'source-layer': 'building',
              type: 'fill-extrusion',
              minzoom: 13.5,
              paint: {
                'fill-extrusion-color': theme === 'dark' ? '#3b4a5e' : '#dbe3ec',
                'fill-extrusion-height': ['coalesce', ['get', 'render_height'], ['get', 'height'], 12],
                'fill-extrusion-base': ['coalesce', ['get', 'render_min_height'], 0],
                'fill-extrusion-opacity': 0.85,
              },
            },
            labelLayer,
          );
        }

        map.addSource('ecopulse-route-fast', { type: 'geojson', data: buildRouteGeoJson(r0?.fastest.coords) });
        map.addLayer({
          id: 'ecopulse-route-fast-line',
          type: 'line',
          source: 'ecopulse-route-fast',
          paint: {
            'line-color': '#f97316',
            'line-width': 5,
            'line-dasharray': [2, 1.6],
            'line-opacity': 0.92,
          },
        });

        map.addSource('ecopulse-route-cool', { type: 'geojson', data: buildRouteGeoJson(r0?.coolest.coords) });
        map.addLayer({
          id: 'ecopulse-route-cool-line',
          type: 'line',
          source: 'ecopulse-route-cool',
          paint: {
            'line-color': '#10b981',
            'line-width': 6,
            'line-opacity': 0.98,
          },
        });

        map.on('click', 'ecopulse-grid-fill', (ev: maplibregl.MapLayerMouseEvent) => {
          const feat = ev.features?.[0];
          const cid = feat?.properties?.id;
          if (typeof cid === 'string') onSelectCell(cid);
        });
        map.on('mouseenter', 'ecopulse-grid-fill', () => {
          map.getCanvas().style.cursor = 'pointer';
        });
        map.on('mouseleave', 'ecopulse-grid-fill', () => {
          map.getCanvas().style.cursor = '';
        });

        syncOverlays(map);
      } catch (err) {
        setHasError(true);
        setStatusMsg(err instanceof Error ? err.message : '3D overlay setup error.');
      }
      map.resize();
    });

    return () => {
      window.clearTimeout(resizeTimer);
      isOrbitingRef.current = false;
      if (orbitRafRef.current) cancelAnimationFrame(orbitRafRef.current);
      for (const m of markersRef.current) m.remove();
      markersRef.current = [];
      map.remove();
      mapRef.current = null;
    };
  }, [theme, center.lat, center.lon]);

  useEffect(() => {
    const map = mapRef.current;
    if (map && map.isStyleLoaded()) syncOverlays(map);
  }, [cells, afterStates, placements, route, layer, selectedCellId]);

  function toggleOrbit() {
    const map = mapRef.current;
    if (!map) return;
    if (isOrbitingRef.current) {
      isOrbitingRef.current = false;
      if (orbitRafRef.current) cancelAnimationFrame(orbitRafRef.current);
      return;
    }
    isOrbitingRef.current = true;
    const step = () => {
      if (!isOrbitingRef.current || !mapRef.current) return;
      mapRef.current.setBearing(mapRef.current.getBearing() + 0.18);
      orbitRafRef.current = requestAnimationFrame(step);
    };
    orbitRafRef.current = requestAnimationFrame(step);
  }

  function resetCamera() {
    isOrbitingRef.current = false;
    if (orbitRafRef.current) cancelAnimationFrame(orbitRafRef.current);
    mapRef.current?.easeTo({
      center: [center.lon, center.lat],
      zoom: 15.1,
      pitch: 58,
      bearing: -24,
      duration: 600,
    });
  }

  return (
    <div className="maplibre-wrap">
      <div ref={containerRef} className="maplibre-canvas" />
      {statusMsg && (
        <div className={hasError ? 'ml-status is-error' : 'ml-status'}>{statusMsg}</div>
      )}
      <div className="ml-controls">
        <button type="button" className="float-pill ml-btn" onClick={toggleOrbit}>
          <RotateCw size={12} /> Orbit 3D
        </button>
        <button type="button" className="float-pill ml-btn" onClick={resetCamera}>
          <Compass size={12} /> Reset View
        </button>
        <span className="ml-hint">Real 3D OSM Buildings · {String(hour).padStart(2, '0')}:00 IST · Right-drag to tilt/rotate</span>
      </div>
    </div>
  );
}
