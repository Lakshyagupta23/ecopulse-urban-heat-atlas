import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  BarChart3,
  BookOpen,
  Download,
  ExternalLink,
  FlaskConical,
  Footprints,
  Globe,
  HeartPulse,
  Map as MapIcon,
  Moon,
  Printer,
  RotateCcw,
  Scale,
  Search,
  SlidersHorizontal,
  Sparkles,
  Sun,
  ThermometerSun,
} from 'lucide-react';
import {
  fetchCities,
  fetchGeocode,
  fetchGrid,
  fetchModels,
  postCompareStrategies,
  postLoadCity,
  postLoadCustomCity,
  postOptimize,
  postPredict,
  postRoute,
  type GeocodePlace,
} from './api';
import AnimatedNumber from './components/AnimatedNumber';
import BenchmarkView from './components/BenchmarkView';
import InterventionIcon from './components/InterventionIcon';
import LabView from './components/LabView';
import PlantingGuideView from './components/PlantingGuideView';
import ThermalMap from './components/ThermalMap';
import {
  formatMetricValue,
  formatPrimaryImpact,
  getActiveMode,
  getDefaultCostMap,
  INTERVENTION_META,
  MODE_CONFIG,
} from './modeConfig';
import type {
  BasemapId,
  CellAfterState,
  CitySummary,
  CompareStrategiesResponse,
  GridResponse,
  InterventionKind,
  LayerId,
  ModelsResponse,
  OptimizeResponse,
  PlanMode,
  RouteResponse,
  ScenarioId,
  ViewTab,
} from './types';

function formatInr(amount: number): string {
  return `₹${(amount / 100000).toFixed(2)}L`;
}

type RailTab = 'plan' | 'route' | 'health';

export default function App() {
  const [theme, setTheme] = useState<'dark' | 'light'>(() => {
    try {
      return localStorage.getItem('ecopulse-theme') === 'light' ? 'light' : 'dark';
    } catch {
      return 'dark';
    }
  });
  const [view, setView] = useState<ViewTab>('map');
  const [railTab, setRailTab] = useState<RailTab>('plan');

  const [cities, setCities] = useState<CitySummary[]>([]);
  const [cityId, setCityId] = useState<string>('cp_delhi');
  const [cityPopOpen, setCityPopOpen] = useState<boolean>(false);
  const [citySearch, setCitySearch] = useState<string>('');
  const [geoResults, setGeoResults] = useState<GeocodePlace[]>([]);
  const [geoBusy, setGeoBusy] = useState<boolean>(false);
  const [scenario, setScenario] = useState<ScenarioId>('summer');
  const [hour, setHour] = useState<number>(14);
  const [hourOverride, setHourOverride] = useState<number | null>(null);
  const [isPlaying, setIsPlaying] = useState<boolean>(false);

  const [layer, setLayer] = useState<LayerId>('temp');
  const [basemap, setBasemap] = useState<BasemapId>('atlas');
  const [viewMode, setViewMode] = useState<'2d' | '3d'>('2d');
  const [compareMode, setCompareMode] = useState<'after' | 'before' | 'split'>('after');

  const [budgetInr, setBudgetInr] = useState<number>(480000);
  const [rainfallMmHr, setRainfallMmHr] = useState<number>(50);
  const [balancedMix, setBalancedMix] = useState<boolean>(true);
  const [showCostEditor, setShowCostEditor] = useState<boolean>(false);
  const [costMap, setCostMap] = useState<Record<InterventionKind, number>>(() => getDefaultCostMap());

  const [grid, setGrid] = useState<GridResponse | null>(null);
  const [models, setModels] = useState<ModelsResponse | null>(null);
  const [selectedCellId, setSelectedCellId] = useState<string | null>(null);
  const [drawerOpen, setDrawerOpen] = useState<boolean>(false);
  const [focusToken, setFocusToken] = useState<number>(0);
  const [searchQuery, setSearchQuery] = useState<string>('');

  const [placements, setPlacements] = useState<Record<string, InterventionKind>>({});
  const [afterStates, setAfterStates] = useState<Record<string, CellAfterState> | null>(null);
  const [optResult, setOptResult] = useState<OptimizeResponse | null>(null);
  const [strategyCompare, setStrategyCompare] = useState<CompareStrategiesResponse | null>(null);

  const [routeStart, setRouteStart] = useState<string>('');
  const [routeEnd, setRouteEnd] = useState<string>('');
  const [routeResult, setRouteResult] = useState<RouteResponse | null>(null);

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    try {
      localStorage.setItem('ecopulse-theme', theme);
    } catch {
      // ignore storage errors
    }
  }, [theme]);

  useEffect(() => {
    fetchModels().then(setModels).catch(() => {});
    fetchCities()
      .then((res) => setCities(res.cities))
      .catch(() => {});
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setDrawerOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  // 24-hour time-lapse playback timer
  useEffect(() => {
    if (!isPlaying) return;
    const id = window.setInterval(() => {
      setHour((prev) => {
        const next = (prev + 1) % 24;
        setHourOverride(next);
        return next;
      });
    }, 950);
    return () => window.clearInterval(id);
  }, [isPlaying]);

  // Fetch active city + scenario (+ optional time-lapse hour)
  useEffect(() => {
    let active = true;
    if (!grid) setLoading(true);
    setError(null);
    fetchGrid(scenario, cityId, hourOverride, rainfallMmHr)
      .then((data) => {
        if (!active) return;
        setGrid(data);
        if (hourOverride === null) {
          setHour(Math.round(data.weather.hour_local) % 24);
        }
        const hottest = [...data.cells].sort((a, b) => b.delta_t_c - a.delta_t_c)[0];
        const seenLm = new Set<string>();
        const lmCells = data.cells.filter((c) => {
          if (seenLm.has(c.landmark_near)) return false;
          seenLm.add(c.landmark_near);
          return true;
        });
        const firstLm = lmCells[0]?.id ?? data.cells[50]?.id ?? '';
        const lastLm = lmCells[lmCells.length - 1]?.id ?? data.cells[340]?.id ?? '';
        setSelectedCellId((prev) => (prev && data.cells.some((c) => c.id === prev) ? prev : hottest?.id ?? null));
        setRouteStart((prev) => (prev && lmCells.some((c) => c.id === prev) ? prev : firstLm));
        setRouteEnd((prev) => (prev && lmCells.some((c) => c.id === prev) && prev !== firstLm ? prev : lastLm));
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : 'Could not load urban grid data.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [scenario, cityId, hourOverride, rainfallMmHr]);

  async function handleCityChange(nextCityId: string) {
    if (nextCityId === cityId) return;
    setBusy(true);
    setIsPlaying(false);
    setError(null);
    setPlacements({});
    setAfterStates(null);
    setOptResult(null);
    setStrategyCompare(null);
    setRouteResult(null);
    setHourOverride(null);
    try {
      const target = cities.find((c) => c.id === nextCityId);
      if (target && !target.cached) {
        await postLoadCity(nextCityId);
        const refreshed = await fetchCities();
        setCities(refreshed.cities);
      }
      setCityId(nextCityId);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not fetch OSM data for that city.');
    } finally {
      setBusy(false);
    }
  }

  async function handleGeocodeSearch() {
    if (citySearch.trim().length < 2) return;
    setGeoBusy(true);
    setError(null);
    try {
      const res = await fetchGeocode(citySearch.trim());
      setGeoResults(res.results);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Online city search failed.');
    } finally {
      setGeoBusy(false);
    }
  }

  async function handlePickCustomCity(place: GeocodePlace) {
    setBusy(true);
    setCityPopOpen(false);
    setIsPlaying(false);
    setError(null);
    setPlacements({});
    setAfterStates(null);
    setOptResult(null);
    setStrategyCompare(null);
    setRouteResult(null);
    setHourOverride(null);
    try {
      const loaded = await postLoadCustomCity(place.name, place.lat, place.lon);
      const refreshed = await fetchCities();
      setCities(refreshed.cities);
      setCityId(loaded.city_id);
      setCitySearch('');
      setGeoResults([]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load custom city online.');
    } finally {
      setBusy(false);
    }
  }

  const handleSelectCell = useCallback((cellId: string) => {
    setSelectedCellId(cellId);
    setDrawerOpen(true);
  }, []);

  const handleFocusCell = useCallback((cellId: string) => {
    setSelectedCellId(cellId);
    setDrawerOpen(true);
    setView('map');
    setFocusToken((t) => t + 1);
  }, []);

  const selectedCell = useMemo(
    () => grid?.cells.find((c) => c.id === selectedCellId) ?? null,
    [grid, selectedCellId],
  );

  const cellById = useMemo(
    () => new Map((grid?.cells ?? []).map((c) => [c.id, c])),
    [grid],
  );

  const searchMatches = useMemo(() => {
    if (!grid || !searchQuery.trim()) return [];
    const q = searchQuery.toLowerCase();
    return grid.cells
      .filter((c) => c.zone_name.toLowerCase().includes(q) || c.landmark_near.toLowerCase().includes(q))
      .sort((a, b) => b.risk_score - a.risk_score)
      .slice(0, 6);
  }, [grid, searchQuery]);

  const landmarkChoices = useMemo(() => {
    if (!grid) return [];
    const seen = new Set<string>();
    return grid.cells.filter((c) => {
      if (seen.has(c.landmark_near)) return false;
      seen.add(c.landmark_near);
      return true;
    });
  }, [grid]);

  const activeMode = getActiveMode(layer);
  const modeCfg = MODE_CONFIG[activeMode];

  const liveSummary = useMemo(() => {
    if (!grid) return null;
    if (!afterStates || compareMode === 'before') return grid.summary;
    const vals = Object.values(afterStates);
    const peak = Math.max(...vals.map((v) => v.predicted_temp_c));
    const peakHi = Math.max(...vals.map((v) => v.heat_index_c ?? v.predicted_temp_c));
    const mean = vals.reduce((acc, v) => acc + v.predicted_temp_c, 0) / vals.length;
    const hr = vals.filter((v) => v.risk_level === 'High' || v.risk_level === 'Extreme').length;
    const floodHr = vals.filter((v) => (v.flood_risk_score ?? 0) >= 52).length;
    return { ...grid.summary, peak_temp_c: peak, peak_heat_index_c: peakHi, mean_temp_c: mean, high_risk_cells: hr, flood_risk_cells: floodHr };
  }, [grid, afterStates, compareMode]);

  const sparkPath = useMemo(() => {
    const preview = grid?.hourly_preview ?? [];
    const useReal = scenario !== 'summer' && preview.length >= 6;
    const pts: string[] = [];
    const fillPts: string[] = [];

    if (useReal) {
      const temps = preview.map((item) => item.temp_c);
      const minT = Math.min(...temps);
      const spanT = Math.max(1.5, Math.max(...temps) - minT);
      preview.forEach((item, idx) => {
        const x = (idx / Math.max(1, preview.length - 1)) * 300;
        const norm = (item.temp_c - minT) / spanT;
        const y = 32 - norm * 25;
        pts.push(`${idx === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`);
        fillPts.push(`${x.toFixed(1)},${y.toFixed(1)}`);
      });
      const markerHour = hourOverride !== null ? hourOverride : Math.round(grid?.weather.hour_local ?? 14);
      const matchIdx = preview.findIndex((it) => Number(it.time.slice(11, 13)) === markerHour % 24);
      const safeIdx = matchIdx >= 0 ? matchIdx : 0;
      const mx = (safeIdx / Math.max(1, preview.length - 1)) * 300;
      const my = 32 - ((preview[safeIdx].temp_c - minT) / spanT) * 25;
      return {
        line: pts.join(' '),
        area: `M0,34 L${fillPts.join(' L')} L300,34 Z`,
        mx,
        my,
        caption: 'Open-Meteo 24h',
      };
    }

    for (let i = 0; i <= 24; i += 2) {
      const wave = 0.5 - 0.5 * Math.cos(((i - 4) / 24) * 2 * Math.PI);
      const x = (i / 24) * 300;
      const y = 32 - wave * 26;
      pts.push(`${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`);
      fillPts.push(`${x.toFixed(1)},${y.toFixed(1)}`);
    }
    const markerHour = hourOverride !== null ? hourOverride : grid ? Math.max(0, Math.min(24, grid.weather.hour_local)) : 14.5;
    const mw = 0.5 - 0.5 * Math.cos(((markerHour - 4) / 24) * 2 * Math.PI);
    return {
      line: pts.join(' '),
      area: `M0,34 L${fillPts.join(' L')} L300,34 Z`,
      mx: (markerHour / 24) * 300,
      my: 32 - mw * 26,
      caption: 'Summer diurnal curve',
    };
  }, [scenario, grid, hourOverride]);

  const priorityItems = useMemo(() => {
    if (!grid) return [];
    if (optResult && optResult.actions.length > 0) {
      return optResult.actions.slice(0, 5).map((a, idx) => {
        const cell = cellById.get(a.cell_id);
        const meta = INTERVENTION_META[a.intervention];
        const metricKey = a.primary_metric ?? meta?.primaryMetric ?? 'temp_drop_c';
        const metricVal = a.primary_value ?? a.direct_cooling_c;
        return {
          rank: idx + 1,
          cellId: a.cell_id,
          zoneName: cell?.zone_name ?? a.cell_id,
          kind: a.intervention,
          actionLabel: meta?.label ?? a.label,
          impactText: formatMetricValue(metricKey, metricVal),
          cost: a.cost_inr,
        };
      });
    }
    const sorted = [...grid.cells].sort((a, b) => {
      if (activeMode === 'flood') return b.flood_risk_score - a.flood_risk_score;
      if (activeMode === 'combined') return b.combined_hazard_score - a.combined_hazard_score;
      if (activeMode === 'health') return b.heat_index_c - a.heat_index_c;
      if (activeMode === 'ndvi') return a.ndvi_proxy - b.ndvi_proxy;
      return b.risk_score - a.risk_score;
    });
    return sorted.slice(0, 5).map((cell, idx) => {
      let recKind: InterventionKind = modeCfg.kinds[0];
      if (activeMode === 'temp') {
        recKind = cell.building_density >= 0.36 ? 'cool_roof' : cell.exposure_weight >= 0.72 ? 'pocket_park' : 'tree';
      } else if (activeMode === 'flood') {
        recKind = cell.sink_depth_m >= 1.2 ? 'storm_drain' : cell.road_impervious >= 0.65 ? 'permeable_paving' : 'bioswale';
      } else if (activeMode === 'combined') {
        recKind = cell.building_density >= 0.35 ? 'green_roof' : cell.sink_depth_m >= 0.9 ? 'rain_garden' : 'tree_bioswale';
      } else if (activeMode === 'health') {
        recKind = cell.exposure_weight >= 0.75 ? 'cool_shelter' : cell.road_impervious >= 0.55 ? 'mist_kiosk' : 'shade_canopy';
      } else if (activeMode === 'ndvi') {
        recKind = cell.green_cover <= 0.12 ? 'native_trees' : cell.road_impervious <= 0.5 ? 'pocket_meadow' : 'shrub_buffer';
      }
      return {
        rank: idx + 1,
        cellId: cell.id,
        zoneName: cell.zone_name,
        kind: recKind,
        actionLabel: `Suggest ${INTERVENTION_META[recKind].shortLabel}`,
        impactText: formatPrimaryImpact(cell, recKind),
        cost: costMap[recKind] ?? INTERVENTION_META[recKind].defaultCost,
      };
    });
  }, [grid, optResult, cellById, costMap, activeMode, modeCfg]);

  async function handleOptimize(targetMode?: PlanMode) {
    if (!grid) return;
    const useMode = targetMode ?? activeMode;
    setBusy(true);
    setError(null);
    try {
      const res = await postOptimize(scenario, budgetInr, {}, balancedMix, cityId, hourOverride, costMap, useMode, rainfallMmHr);
      setOptResult(res);
      setPlacements(res.placements);
      setAfterStates(res.cells_after);
      setCompareMode('after');
      setLayer(useMode === 'temp' ? 'plan' : useMode);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to run optimizer.');
    } finally {
      setBusy(false);
    }
  }

  async function handleCompareStrategies() {
    setBusy(true);
    setError(null);
    try {
      const cmp = await postCompareStrategies(scenario, budgetInr, cityId, hourOverride, costMap, activeMode, rainfallMmHr);
      setStrategyCompare(cmp);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Strategy comparison failed.');
    } finally {
      setBusy(false);
    }
  }

  async function handleComputeRoute() {
    if (!routeStart || !routeEnd || routeStart === routeEnd) return;
    setBusy(true);
    setError(null);
    try {
      const res = await postRoute(cityId, scenario, hourOverride, routeStart, routeEnd, placements);
      setRouteResult(res);
      setView('map');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Route computation failed.');
    } finally {
      setBusy(false);
    }
  }

  async function handleToggleIntervention(kind: InterventionKind) {
    if (!grid || !selectedCell) return;
    setBusy(true);
    setError(null);
    const nextPlacements = { ...placements };
    if (nextPlacements[selectedCell.id] === kind) delete nextPlacements[selectedCell.id];
    else nextPlacements[selectedCell.id] = kind;
    try {
      if (Object.keys(nextPlacements).length === 0) {
        setPlacements({});
        setAfterStates(null);
        setOptResult(null);
        setCompareMode('after');
      } else {
        const res = await postPredict(scenario, nextPlacements, cityId, hourOverride, costMap, rainfallMmHr);
        setPlacements(nextPlacements);
        setAfterStates(res.cells_after);
        setCompareMode('after');
        setOptResult(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not recalculate cooling impact.');
    } finally {
      setBusy(false);
    }
  }

  async function handleApplyParetoPlan(nextPlacements: Record<string, InterventionKind>, planMode: PlanMode = 'temp') {
    setBusy(true);
    setError(null);
    try {
      const res = await postPredict(scenario, nextPlacements, cityId, hourOverride, costMap, rainfallMmHr);
      setPlacements(nextPlacements);
      setAfterStates(res.cells_after);
      setOptResult(null);
      setCompareMode('after');
      setLayer(planMode === 'temp' ? 'plan' : planMode);
      setView('map');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not apply Pareto plan.');
    } finally {
      setBusy(false);
    }
  }

  function handleReset() {
    setPlacements({});
    setAfterStates(null);
    setOptResult(null);
    setStrategyCompare(null);
    setRouteResult(null);
    setCompareMode('after');
    if (layer === 'plan') setLayer('temp');
  }

  function handleExportCsv() {
    if (!grid) return;
    const entries = optResult
      ? optResult.actions.map((a) => ({
          cell_id: a.cell_id,
          label: INTERVENTION_META[a.intervention]?.label ?? a.label,
          cost_inr: a.cost_inr,
          impact: formatMetricValue(a.primary_metric ?? INTERVENTION_META[a.intervention]?.primaryMetric, a.primary_value ?? a.direct_cooling_c),
        }))
      : Object.entries(placements).map(([cell_id, intervention]) => {
          const c = cellById.get(cell_id);
          const meta = INTERVENTION_META[intervention];
          return {
            cell_id,
            label: meta?.label ?? intervention,
            cost_inr: costMap[intervention] ?? meta?.defaultCost ?? 15000,
            impact: c ? formatPrimaryImpact(c, intervention) : '-',
          };
        });
    if (entries.length === 0) return;
    const header = 'Rank,Zone Name,Action,Latitude,Longitude,Paved %,Green %,Primary Impact,Cost INR,Deployment Hint\n';
    const body = entries
      .map((a, i) => {
        const c = cellById.get(a.cell_id);
        return [
          i + 1,
          `"${c?.zone_name ?? a.cell_id}"`,
          `"${a.label}"`,
          c?.lat ?? '',
          c?.lon ?? '',
          c ? (c.road_impervious * 100).toFixed(0) : '',
          c ? (c.green_cover * 100).toFixed(0) : '',
          `"${a.impact}"`,
          a.cost_inr,
          `"${(c?.best_action_hint ?? '').replace(/"/g, "'")}"`,
        ].join(',');
      })
      .join('\n');
    const blob = new Blob([header + body], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `EcoPulse_${cityId}_${activeMode}_Action_Plan.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }

  if (loading && !grid) {
    return <div className="loading-screen">Loading Urban Heat Atlas...</div>;
  }

  const hasPlan = Object.keys(placements).length > 0;

  return (
    <div className="app-shell">
      {busy && <div className="top-progress" aria-hidden="true" />}

      <header className="topbar">
        <div className="topbar-left">
          <div className="brand-lockup">
            <div className="brand-mark">
              <ThermometerSun size={17} />
            </div>
            <span className="brand-title">EcoPulse</span>
          </div>
          <span className="brand-divider" />
          <div className="city-picker-wrap">
            <select
              className="city-select"
              aria-label="Select city"
              value={cityId}
              onChange={(e) => void handleCityChange(e.target.value)}
              disabled={busy}
            >
              {(cities.length ? cities : [{ id: 'cp_delhi', short_name: 'Connaught Place', cached: true, name: '', center: { lat: 0, lon: 0 } }]).map((c) => (
                <option key={c.id} value={c.id}>
                  {c.short_name}{c.cached ? '' : ' (fetch)'}
                </option>
              ))}
            </select>
            <button
              type="button"
              className="city-add-btn"
              onClick={() => setCityPopOpen((v) => !v)}
              title="Search and load any city online"
              aria-label="Search and load any city online"
            >
              <Globe size={15} />
            </button>
            {cityPopOpen && (
              <div className="city-popover" role="dialog" aria-label="Load any city online">
                <div className="section-title">Load any city online</div>
                <div className="city-popover-row">
                  <input
                    type="text"
                    className="city-popover-input"
                    placeholder="e.g., Jaipur, Pune, Mumbai, London"
                    value={citySearch}
                    onChange={(e) => setCitySearch(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') void handleGeocodeSearch();
                    }}
                  />
                  <button type="button" className="btn-primary" onClick={() => void handleGeocodeSearch()} disabled={geoBusy}>
                    {geoBusy ? '...' : 'Find'}
                  </button>
                </div>
                {geoResults.length > 0 && (
                  <div className="city-pop-results">
                    {geoResults.map((p) => (
                      <button
                        key={`${p.lat}-${p.lon}`}
                        type="button"
                        className="city-pop-item"
                        onClick={() => void handlePickCustomCity(p)}
                      >
                        <strong>{p.short_name}</strong>
                        <span className="city-pop-sub">{p.name.slice(0, 56)}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        <nav className="view-tabs" aria-label="Primary views">
          <button type="button" className={`view-tab ${view === 'map' ? 'is-active' : ''}`} onClick={() => setView('map')}>
            <MapIcon size={14} /> Heat Atlas
          </button>
          <button type="button" className={`view-tab ${view === 'guide' ? 'is-active' : ''}`} onClick={() => setView('guide')}>
            <BookOpen size={14} /> Action Guide
          </button>
          <button type="button" className={`view-tab ${view === 'lab' ? 'is-active' : ''}`} onClick={() => setView('lab')}>
            <FlaskConical size={14} /> Lab
          </button>
          <button type="button" className={`view-tab ${view === 'models' ? 'is-active' : ''}`} onClick={() => setView('models')}>
            <BarChart3 size={14} /> ML & Data
          </button>
        </nav>

        <div className="topbar-right">
          <div className="segmented" aria-label="Weather scenario">
            <button
              type="button"
              className={`seg-btn ${scenario === 'live' ? 'is-active' : ''}`}
              onClick={() => {
                setIsPlaying(false);
                setHourOverride(null);
                setScenario('live');
              }}
            >
              Live
            </button>
            <button
              type="button"
              className={`seg-btn ${scenario === 'plus3h' ? 'is-active' : ''}`}
              onClick={() => {
                setIsPlaying(false);
                setHourOverride(null);
                setScenario('plus3h');
              }}
            >
              +3h
            </button>
            <button
              type="button"
              className={`seg-btn is-peak ${scenario === 'summer' ? 'is-active' : ''}`}
              onClick={() => {
                setIsPlaying(false);
                setHourOverride(null);
                setScenario('summer');
              }}
            >
              Peak
            </button>
          </div>
          <button
            type="button"
            className="btn-ghost"
            onClick={() => window.print()}
            title="Print 1-page formatted summary brief"
            aria-label="Print one-page summary brief"
          >
            <Printer size={14} /> Brief
          </button>
          <button
            type="button"
            className="theme-toggle"
            onClick={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
            aria-label={theme === 'dark' ? 'Switch to daylight mode' : 'Switch to midnight radar mode'}
          >
            {theme === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
          </button>
          <button type="button" className="btn-primary" onClick={handleExportCsv} disabled={!hasPlan}>
            <Download size={13} /> CSV
          </button>
        </div>
      </header>

      {view === 'map' && grid && liveSummary && (
        <main className="map-stage">
          <aside className="floating-rail" aria-label="Cooling controls">
            <div className="rail-tabs" role="tablist">
              <button type="button" className={`rail-tab ${railTab === 'plan' ? 'is-active' : ''}`} onClick={() => setRailTab('plan')}>
                <Sparkles size={12} /> Plan
              </button>
              <button type="button" className={`rail-tab ${railTab === 'route' ? 'is-active' : ''}`} onClick={() => setRailTab('route')}>
                <Footprints size={12} /> Cool-Walk
              </button>
              <button type="button" className={`rail-tab ${railTab === 'health' ? 'is-active' : ''}`} onClick={() => setRailTab('health')}>
                <HeartPulse size={12} /> Advisory
              </button>
            </div>

            <div className="rail-scroll">
              {error && (
                <div className="rail-section">
                  <div className="error-banner">{error}</div>
                </div>
              )}

              {grid.data_quality && (!grid.data_quality.osm_real || !grid.data_quality.elevation_real || grid.weather_mode === 'cached') && (
                <div className="rail-section">
                  <div className="dq-warning">
                    {!grid.data_quality.osm_real
                      ? 'Estimated morphology fallback active (Overpass was unavailable). '
                      : ''}
                    {!grid.data_quality.elevation_real
                      ? 'Fallback elevation used (DEM API was unavailable). '
                      : ''}
                    {grid.weather_mode === 'cached'
                      ? 'Using cached local weather snapshot.'
                      : ''}
                  </div>
                </div>
              )}

              <section className="rail-section">
                <div className="search-jump">
                  <Search size={13} className="search-icon" />
                  <input
                    type="text"
                    className="search-jump-input"
                    placeholder={`Jump to landmark in ${grid.zone.split(',')[0]}...`}
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                  />
                  {searchMatches.length > 0 && (
                    <div className="search-results">
                      {searchMatches.map((m) => (
                        <button
                          key={m.id}
                          type="button"
                          className="search-result-item"
                          onClick={() => {
                            handleFocusCell(m.id);
                            setSearchQuery('');
                          }}
                        >
                          <span>{m.zone_name}</span>
                          <span className="mono-val">{m.predicted_temp_c.toFixed(1)}°</span>
                        </button>
                      ))}
                    </div>
                  )}
                </div>

                <div className="hero-temp-row">
                  <div className="hero-temp-figure">
                    <span className={`hero-temp-num ${liveSummary.peak_temp_c >= 40 ? 'is-hot' : ''}`}>
                      <AnimatedNumber value={liveSummary.peak_temp_c} decimals={1} />
                    </span>
                    <span className="hero-temp-unit">°C</span>
                  </div>
                  <div className="hero-meta-stack">
              <span className="hero-meta-line">{compareMode === 'before' && hasPlan ? 'Baseline peak' : `HI ${liveSummary.peak_heat_index_c.toFixed(1)}°C`}</span>
              <span className="hero-meta-line">RH {grid.weather.rh_pct.toFixed(0)}% · {grid.weather.wind_kmh.toFixed(1)} km/h</span>
              {scenario === 'summer' && grid.summer_peak_source && (
                <span className="hero-meta-line">{grid.summer_peak_source.replace('Open-Meteo Archive', 'Archive')}</span>
              )}
                  </div>
                </div>

                <div className="inline-stats">
                  <div>
                    <div className="inline-stat-k">Avg Temp</div>
                    <div className="inline-stat-v"><AnimatedNumber value={liveSummary.mean_temp_c} decimals={1} suffix="°C" /></div>
                  </div>
                  <div>
                    <div className="inline-stat-k">High-Risk</div>
                    <div className={`inline-stat-v ${liveSummary.high_risk_cells > 40 ? 'is-alert' : 'is-teal'}`}>
                      <AnimatedNumber value={liveSummary.high_risk_cells} decimals={0} />
                    </div>
                  </div>
                  <div>
                    <div className="inline-stat-k">Solar</div>
                    <div className="inline-stat-v">{grid.weather.solar_wm2.toFixed(0)} W</div>
                  </div>
                </div>

                <div className="spark-wrap">
                  <div className="spark-head">
                    <span>{sparkPath.caption}</span>
                    <span className="mono-val">{grid.weather.time_label}</span>
                  </div>
                  <svg key={`${scenario}-${cityId}`} className="spark-svg" viewBox="0 0 300 38" preserveAspectRatio="none" aria-hidden="true">
                    <path d={sparkPath.area} fill="var(--spark-fill)" />
                    <path className="spark-line" d={sparkPath.line} fill="none" stroke="var(--accent)" strokeWidth="2" strokeLinecap="round" />
                    <circle className="spark-dot" cx={sparkPath.mx} cy={sparkPath.my} r="4.2" fill="var(--thermal-extreme)" stroke="var(--bg-surface)" strokeWidth="1.8" />
                  </svg>
                </div>
              </section>

              {railTab === 'plan' && (
                <>
                  <section className="rail-section">
                    <div className="section-head-row">
                      <h2 className="section-title">{modeCfg.title}</h2>
                      <span className="mono-readout">{formatInr(budgetInr)}</span>
                    </div>
                    <p className="hero-caption">{modeCfg.hint}</p>
                    <input
                      type="range"
                      className="budget-slider"
                      min={120000}
                      max={1500000}
                      step={30000}
                      value={budgetInr}
                      onChange={(e) => setBudgetInr(Number(e.target.value))}
                    />
                    <div className="slider-bounds">
                      <span>₹1.2L</span>
                      <span>₹15.0L</span>
                    </div>
                    {(activeMode === 'flood' || activeMode === 'combined') && (
                      <div className="rain-control">
                        <div className="section-head-row">
                          <span className="subtle-meta">Monsoon rain rate</span>
                          <span className="mono-readout">{rainfallMmHr} mm/hr</span>
                        </div>
                        <input
                          id="rainfall-slider"
                          name="rainfall_mm_hr"
                          type="range"
                          className="budget-slider"
                          aria-label="Monsoon rainfall intensity mm per hour"
                          min={20}
                          max={150}
                          step={10}
                          value={rainfallMmHr}
                          onChange={(e) => setRainfallMmHr(Number(e.target.value))}
                        />
                        <div className="slider-bounds">
                          <span>20 light</span>
                          <span>50 heavy</span>
                          <span>150 cloudburst</span>
                        </div>
                      </div>
                    )}
                    <label className="toggle-line">
                      <input type="checkbox" checked={balancedMix} onChange={(e) => setBalancedMix(e.target.checked)} />
                      <span>{modeCfg.mixToggleLabel}</span>
                    </label>
                    <button type="button" className="cost-editor-toggle" onClick={() => setShowCostEditor((v) => !v)}>
                      <SlidersHorizontal size={12} /> {showCostEditor ? 'Hide custom unit costs' : 'Edit intervention costs (₹)'}
                    </button>
                    {showCostEditor && (
                      <div className="cost-editor-grid">
                        {modeCfg.kinds.map((k) => {
                          const meta = INTERVENTION_META[k];
                          return (
                            <label key={k} className="cost-field">
                              {meta.shortLabel} ₹
                              <input
                                type="number"
                                min={meta.minCost}
                                step={1000}
                                value={costMap[k] ?? meta.defaultCost}
                                onChange={(e) =>
                                  setCostMap((m) => ({
                                    ...m,
                                    [k]: Math.max(meta.minCost, Number(e.target.value) || meta.defaultCost),
                                  }))
                                }
                              />
                            </label>
                          );
                        })}
                      </div>
                    )}
                    <div className="btn-pair">
                      <button type="button" className="btn-primary btn-full" onClick={() => void handleOptimize()} disabled={busy}>
                        <Sparkles size={14} /> {busy ? 'Computing...' : `Generate ${modeCfg.label} plan`}
                      </button>
                      <button type="button" className="btn-ghost btn-compare" onClick={() => void handleCompareStrategies()} disabled={busy} title="Compare Cost-Optimal vs Balanced Mix">
                        <Scale size={14} /> Compare
                      </button>
                      <button type="button" className="btn-ghost btn-icon-sq" onClick={handleReset} title="Clear plan">
                        <RotateCcw size={15} />
                      </button>
                    </div>

                    {strategyCompare && (() => {
                      const cmpMode = strategyCompare.mode ?? activeMode;
                      const cmpCfg = MODE_CONFIG[cmpMode];
                      const pickScore = (s: CompareStrategiesResponse['cost_optimal']) =>
                        cmpMode === 'flood'
                          ? (s.impact.flood_risk_drop_avg ?? 0)
                          : cmpMode === 'combined'
                            ? (s.impact.combined_drop_avg ?? 0)
                            : cmpMode === 'health'
                              ? (s.impact.mean_hi_drop_c ?? 0)
                              : cmpMode === 'ndvi'
                                ? (s.impact.mean_ndvi_gain ?? 0)
                                : s.impact.exposure_reduction_pct;
                      const fmtCmp = (v: number) =>
                        cmpMode === 'flood' || cmpMode === 'combined'
                          ? `-${v.toFixed(1)} pts`
                          : cmpMode === 'health'
                            ? `-${v.toFixed(2)}°C HI`
                            : cmpMode === 'ndvi'
                              ? `+${v.toFixed(3)} NDVI`
                              : `-${v.toFixed(1)}% exp`;
                      const cScore = pickScore(strategyCompare.cost_optimal);
                      const bScore = pickScore(strategyCompare.balanced_mix);
                      return (
                        <div className="compare-cards">
                          <div className={`compare-card ${cScore >= bScore ? 'is-winner' : ''}`}>
                            <span className="compare-head">Cost-Optimal</span>
                            <span className="compare-stat">{fmtCmp(cScore)}</span>
                            <span className="subtle-meta">
                              {cmpCfg.kinds.map((k) => `${strategyCompare.cost_optimal.counts[k] ?? 0} ${INTERVENTION_META[k].shortLabel.split(' ')[0]}`).join(' / ')}
                            </span>
                          </div>
                          <div className={`compare-card ${bScore > cScore ? 'is-winner' : ''}`}>
                            <span className="compare-head">Balanced Mix</span>
                            <span className="compare-stat">{fmtCmp(bScore)}</span>
                            <span className="subtle-meta">
                              {cmpCfg.kinds.map((k) => `${strategyCompare.balanced_mix.counts[k] ?? 0} ${INTERVENTION_META[k].shortLabel.split(' ')[0]}`).join(' / ')}
                            </span>
                          </div>
                        </div>
                      );
                    })()}

                    {optResult && (() => {
                      const resMode = optResult.mode ?? activeMode;
                      const resCfg = MODE_CONFIG[resMode];
                      const primaryVal =
                        resMode === 'flood'
                          ? (optResult.impact.flood_risk_drop_avg ?? 0)
                          : resMode === 'combined'
                            ? (optResult.impact.combined_drop_avg ?? 0)
                            : resMode === 'health'
                              ? (optResult.impact.mean_hi_drop_c ?? 0)
                              : resMode === 'ndvi'
                                ? (optResult.impact.mean_ndvi_gain ?? 0)
                                : optResult.impact.mean_temp_drop_c;
                      const primaryNode =
                        resMode === 'flood' || resMode === 'combined' ? (
                          <AnimatedNumber value={primaryVal} decimals={1} prefix="-" suffix=" pts" />
                        ) : resMode === 'ndvi' ? (
                          <AnimatedNumber value={primaryVal} decimals={3} prefix="+" />
                        ) : (
                          <AnimatedNumber value={primaryVal} decimals={2} prefix="-" suffix="°C" />
                        );
                      const secNode =
                        resMode === 'flood' ? (
                          <AnimatedNumber value={optResult.impact.flood_high_reduced ?? 0} decimals={0} suffix=" cells" />
                        ) : resMode === 'combined' || resMode === 'ndvi' ? (
                          <AnimatedNumber value={optResult.impact.mean_temp_drop_c} decimals={2} prefix="-" suffix="°C" />
                        ) : (
                          <AnimatedNumber value={optResult.impact.exposure_reduction_pct} decimals={1} suffix="%" />
                        );
                      return (
                        <div className="plan-outcome">
                          <div className="outcome-top">
                            <div>
                              <div className="outcome-metric-label">{resCfg.primaryStatLabel}</div>
                              <div className="outcome-metric-val">{primaryNode}</div>
                            </div>
                            <div>
                              <div className="outcome-metric-label">{resCfg.secondaryStatLabel}</div>
                              <div className="outcome-metric-val is-right">{secNode}</div>
                            </div>
                          </div>
                          <div className="outcome-counts">
                            {resCfg.kinds.map((k) => (
                              <span key={k} className="outcome-count-item">
                                <InterventionIcon kind={k} size={12} /> {optResult.counts[k] ?? 0}
                              </span>
                            ))}
                          </div>
                          {optResult.roi_5yr && optResult.roi_5yr.total_5yr_kwh_saved > 0 ? (
                            <div className="roi-strip">
                              <div>
                                <div className="roi-cell-k">5-yr saved</div>
                                <div className="roi-cell-v">₹{(optResult.roi_5yr.total_5yr_inr_saved / 100000).toFixed(1)}L</div>
                              </div>
                              <div>
                                <div className="roi-cell-k">CO₂ cut</div>
                                <div className="roi-cell-v">{optResult.roi_5yr.total_5yr_co2_tonnes.toFixed(1)}t</div>
                              </div>
                              <div>
                                <div className="roi-cell-k">Payback</div>
                                <div className="roi-cell-v">{optResult.roi_5yr.estimated_payback_years}y</div>
                              </div>
                            </div>
                          ) : (
                            <div className="subtle-meta">Direct hazard relief (no artificial AC-bill payback).</div>
                          )}
                        </div>
                      );
                    })()}
                  </section>

                  <section className="rail-section">
                    <div className="section-head-row">
                      <h2 className="section-title">{optResult ? 'Priority deployments' : `Top ${modeCfg.label.toLowerCase()} blocks`}</h2>
                      <span className="subtle-meta">Click to inspect</span>
                    </div>
                    <div className="priority-rows">
                      {priorityItems.map((item) => (
                        <button
                          key={item.cellId}
                          type="button"
                          className={`priority-row ${selectedCellId === item.cellId && drawerOpen ? 'is-selected' : ''}`}
                          onClick={() => handleFocusCell(item.cellId)}
                        >
                          <div className="priority-row-main">
                            <div className="priority-row-name">{item.rank}. {item.zoneName}</div>
                            <div className="priority-row-sub">
                              <InterventionIcon kind={item.kind} size={11} />
                              {item.actionLabel}
                            </div>
                          </div>
                          <div className="priority-row-right">
                            <div className="priority-drop">{item.impactText}</div>
                            <div className="priority-cost">₹{(item.cost / 1000).toFixed(0)}k</div>
                          </div>
                        </button>
                      ))}
                    </div>
                  </section>
                </>
              )}

              {railTab === 'route' && (
                <section className="rail-section">
                  <div className="section-head-row">
                    <h2 className="section-title">Cool-Walk route finder</h2>
                    <span className="subtle-meta">{routeResult?.route_mode === 'street_graph' ? 'OSM Street Graph' : 'Dijkstra'}</span>
                  </div>
                  <p className="hero-caption">
                    Compares the shortest walk against the coolest shaded path using real heat risk and any trees you place.
                  </p>
                  <div className="route-select-group">
                    <label className="route-label">
                      Start landmark
                      <select className="route-select" value={routeStart} onChange={(e) => setRouteStart(e.target.value)}>
                        {landmarkChoices.map((c) => (
                          <option key={c.id} value={c.id}>{c.landmark_near}</option>
                        ))}
                      </select>
                    </label>
                    <label className="route-label">
                      Destination
                      <select className="route-select" value={routeEnd} onChange={(e) => setRouteEnd(e.target.value)}>
                        {landmarkChoices.map((c) => (
                          <option key={c.id} value={c.id}>{c.landmark_near}</option>
                        ))}
                      </select>
                    </label>
                  </div>
                  <div className="btn-pair">
                    <button type="button" className="btn-primary btn-full" onClick={() => void handleComputeRoute()} disabled={busy || routeStart === routeEnd}>
                      <Footprints size={14} /> Compare walking paths
                    </button>
                    {routeResult && (
                      <button type="button" className="btn-ghost btn-icon-sq" onClick={() => setRouteResult(null)} title="Clear route">
                        <RotateCcw size={15} />
                      </button>
                    )}
                  </div>

                  {routeResult && (
                    <div className="route-compare">
                      <div className="route-card is-cool">
                        <div>
                          <div className="route-name">Coolest Path (Green)</div>
                          <div className="route-sub">{routeResult.coolest.distance_m}m · {routeResult.coolest.walk_minutes} min · {routeResult.coolest.avg_green_pct}% green</div>
                        </div>
                        <div className="route-temp">{routeResult.coolest.avg_temp_c.toFixed(1)}°</div>
                      </div>
                      <div className="route-card is-fast">
                        <div>
                          <div className="route-name">Fastest Path (Dashed)</div>
                          <div className="route-sub">{routeResult.fastest.distance_m}m · {routeResult.fastest.walk_minutes} min · {routeResult.fastest.avg_green_pct}% green</div>
                        </div>
                        <div className="route-temp">{routeResult.fastest.avg_temp_c.toFixed(1)}°</div>
                      </div>
                      <p className="hero-caption">
                        {routeResult.comparison.same_route
                          ? 'Direct path is already the coolest corridor.'
                          : `Cool-Walk saves ${routeResult.comparison.temp_saved_c.toFixed(2)}°C avg exposure for +${routeResult.comparison.extra_minutes} min walk (+${routeResult.comparison.extra_distance_m}m).`}
                      </p>
                      {routeResult.coolest.coords.length >= 2 && (
                        <>
                          <a
                            className="btn-primary btn-full gmaps-link"
                            href={(() => {
                              const pts = routeResult.coolest.coords;
                              const origin = `${pts[0][0]},${pts[0][1]}`;
                              const dest = `${pts[pts.length - 1][0]},${pts[pts.length - 1][1]}`;
                              const wpIdx =
                                pts.length >= 8
                                  ? [Math.floor(pts.length * 0.25), Math.floor(pts.length * 0.5), Math.floor(pts.length * 0.75)]
                                  : pts.length >= 4
                                    ? [Math.floor(pts.length / 2)]
                                    : [];
                              const wp = wpIdx.length
                                ? `&waypoints=${wpIdx.map((i) => `${pts[i][0]},${pts[i][1]}`).join('|')}`
                                : '';
                              return `https://www.google.com/maps/dir/?api=1&origin=${origin}&destination=${dest}${wp}&travelmode=walking`;
                            })()}
                            target="_blank"
                            rel="noreferrer"
                          >
                            <ExternalLink size={13} /> Open Cool-Walk in Google Maps
                          </a>
                          <div className="subtle-meta">
                            {routeResult.route_mode === 'street_graph'
                              ? 'Snapped to real walkable OSM streets & footpaths.'
                              : 'Grid-level ~150m corridor (snaps to walkable streets in Google Maps).'}
                          </div>
                        </>
                      )}
                    </div>
                  )}
                </section>
              )}

              {railTab === 'health' && (
                <section className="rail-section">
                  <div className="section-head-row">
                    <h2 className="section-title">Heat-health advisory</h2>
                    <button type="button" className="link-btn" onClick={() => setLayer('health')}>View layer</button>
                  </div>
                  <div className={`advisory-banner is-${grid.advisory.tier.toLowerCase()}`}>
                    <div className="advisory-tier">{grid.advisory.tier} Level</div>
                    <div className="advisory-nums">
                      <span>HI {grid.advisory.heat_index_c}°C</span>
                      <span>Drink {grid.advisory.hydration_ml_hr} ml/h</span>
                      <span>Rest {grid.advisory.rest_min_hr} min/h</span>
                    </div>
                  </div>
                  <div className="group-list">
                    <div className="group-item">
                      <div className="group-title">Outdoor workers</div>
                      <div className="group-copy">{grid.advisory.groups.outdoor_workers}</div>
                    </div>
                    <div className="group-item">
                      <div className="group-title">Seniors (65+)</div>
                      <div className="group-copy">{grid.advisory.groups.seniors}</div>
                    </div>
                    <div className="group-item">
                      <div className="group-title">Students & commuters</div>
                      <div className="group-copy">{grid.advisory.groups.commuters}</div>
                    </div>
                  </div>
                  <p className="hero-caption">{grid.satellite_note}</p>
                </section>
              )}
            </div>
          </aside>

          <ThermalMap
            center={grid.center}
            bbox={grid.bbox}
            cityId={cityId}
            landmarks={grid.landmarks ?? []}
            cells={grid.cells}
            afterStates={afterStates}
            placements={placements}
            layer={layer}
            onChangeLayer={setLayer}
            basemap={basemap}
            onChangeBasemap={setBasemap}
            viewMode={viewMode}
            onChangeViewMode={setViewMode}
            theme={theme}
            compareMode={compareMode}
            onChangeCompareMode={setCompareMode}
            route={routeResult}
            selectedCell={selectedCell}
            drawerOpen={drawerOpen}
            onCloseDrawer={() => setDrawerOpen(false)}
            focusToken={focusToken}
            onSelectCell={handleSelectCell}
            onToggleIntervention={handleToggleIntervention}
            busy={busy}
            ambientTempC={grid.summary.ambient_temp_c}
            costMap={costMap}
            ndviSource={grid.ndvi_source ?? 'OSM proxy'}
            hour={hour}
            isPlaying={isPlaying}
            onTogglePlay={() => setIsPlaying((p) => !p)}
            onChangeHour={(h) => {
              setIsPlaying(false);
              setHour(h);
              setHourOverride(h);
            }}
          />
        </main>
      )}

      {view === 'guide' && grid && (
        <PlantingGuideView
          cityName={grid.zone}
          cells={grid.cells}
          howToDeploy={grid.how_to_deploy}
          optResult={optResult}
          placements={placements}
          costMap={costMap}
          initialMode={activeMode}
          onFocusCell={handleFocusCell}
          onExportCsv={handleExportCsv}
          onRunOptimizer={(m) => {
            setView('map');
            void handleOptimize(m);
          }}
        />
      )}

      {view === 'lab' && grid && (
        <LabView
          cityId={cityId}
          cityName={grid.zone}
          cells={grid.cells}
          activeMode={activeMode}
          scenario={scenario}
          hour={hourOverride}
          budgetInr={budgetInr}
          costMap={costMap}
          onApplyParetoPlan={(p, m) => void handleApplyParetoPlan(p, m)}
        />
      )}

      {view === 'models' && <BenchmarkView models={models} grid={grid} />}

      {/* Print-Ready One-Page PDF Brief */}
      {grid && liveSummary && (
        <section className="print-brief">
          <h1>EcoPulse Action Brief - {grid.zone}</h1>
          <p>
            Scenario: {grid.weather.time_label} | Ambient {grid.summary.ambient_temp_c}°C | Heat Advisory: {grid.advisory.tier} (HI {grid.advisory.heat_index_c}°C)
          </p>
          <div className="print-grid">
            <div className="print-kpi"><strong>Peak Temp</strong><div>{liveSummary.peak_temp_c.toFixed(1)}°C</div></div>
            <div className="print-kpi"><strong>Mean Temp</strong><div>{liveSummary.mean_temp_c.toFixed(1)}°C</div></div>
            <div className="print-kpi"><strong>Budget</strong><div>{optResult ? formatInr(optResult.spent_inr) : formatInr(budgetInr)}</div></div>
            <div className="print-kpi"><strong>Exposure Cut</strong><div>{optResult ? `${optResult.impact.exposure_reduction_pct.toFixed(1)}%` : '-'}</div></div>
          </div>
          <h3>Top Priority Deployment Sites</h3>
          <table className="print-table">
            <thead>
              <tr><th>#</th><th>Landmark / Block</th><th>Action</th><th>Primary Impact</th><th>Cost (INR)</th></tr>
            </thead>
            <tbody>
              {priorityItems.map((it) => (
                <tr key={it.cellId}>
                  <td>{it.rank}</td>
                  <td>{it.zoneName}</td>
                  <td>{it.actionLabel}</td>
                  <td>{it.impactText}</td>
                  <td>₹{it.cost.toLocaleString('en-IN')}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {optResult?.roi_5yr && (
            <p>
              <strong>5-Year Engineering Estimate:</strong> {(optResult.roi_5yr.total_5yr_kwh_saved / 1000).toFixed(1)} MWh AC saved | ₹{(optResult.roi_5yr.total_5yr_inr_saved / 100000).toFixed(2)}L saved | {optResult.roi_5yr.total_5yr_co2_tonnes.toFixed(1)} tonnes CO₂ cut | Payback ~{optResult.roi_5yr.estimated_payback_years} years.
            </p>
          )}
          <p><small>Generated by EcoPulse (Lakshya Gupta 2300301530072 & Sthal Pathak 2300301530128 | Supervisor: Dr. Mamta Bisht). Inputs: real OSM & Open-Meteo data; labels: physics-calibrated proxy.</small></p>
        </section>
      )}
    </div>
  );
}
