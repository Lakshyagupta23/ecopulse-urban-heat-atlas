import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  BarChart3,
  BookOpen,
  Building2,
  Download,
  Leaf,
  Map as MapIcon,
  MapPin,
  Moon,
  RotateCcw,
  Sparkles,
  Sun,
  ThermometerSun,
  Trees,
} from 'lucide-react';
import { fetchGrid, fetchModels, postOptimize, postPredict } from './api';
import AnimatedNumber from './components/AnimatedNumber';
import BenchmarkView from './components/BenchmarkView';
import PlantingGuideView from './components/PlantingGuideView';
import ThermalMap from './components/ThermalMap';
import type {
  BasemapId,
  CellAfterState,
  GridResponse,
  InterventionKind,
  LayerId,
  ModelsResponse,
  OptimizeResponse,
  ScenarioId,
  ViewTab,
} from './types';

function formatInr(amount: number): string {
  return `₹${(amount / 100000).toFixed(2)}L`;
}

export default function App() {
  const [theme, setTheme] = useState<'dark' | 'light'>(() => {
    try {
      const saved = localStorage.getItem('ecopulse-theme');
      return saved === 'light' ? 'light' : 'dark';
    } catch {
      return 'dark';
    }
  });
  const [view, setView] = useState<ViewTab>('map');
  const [scenario, setScenario] = useState<ScenarioId>('summer');
  const [layer, setLayer] = useState<LayerId>('temp');
  const [basemap, setBasemap] = useState<BasemapId>('atlas');
  const [compareMode, setCompareMode] = useState<'after' | 'before'>('after');
  const [budgetInr, setBudgetInr] = useState<number>(480000);
  const [balancedMix, setBalancedMix] = useState<boolean>(true);

  const [grid, setGrid] = useState<GridResponse | null>(null);
  const [models, setModels] = useState<ModelsResponse | null>(null);

  const [selectedCellId, setSelectedCellId] = useState<string | null>(null);
  const [drawerOpen, setDrawerOpen] = useState<boolean>(false);
  const [focusToken, setFocusToken] = useState<number>(0);
  const [placements, setPlacements] = useState<Record<string, InterventionKind>>({});
  const [afterStates, setAfterStates] = useState<Record<string, CellAfterState> | null>(null);
  const [optResult, setOptResult] = useState<OptimizeResponse | null>(null);

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    try {
      localStorage.setItem('ecopulse-theme', theme);
    } catch {
      // ignore storage errors in restricted browsing modes
    }
  }, [theme]);

  useEffect(() => {
    fetchModels().then(setModels).catch(() => {});
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setDrawerOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    fetchGrid(scenario)
      .then((data) => {
        if (!active) return;
        setGrid(data);
        const hottest = [...data.cells].sort((a, b) => b.delta_t_c - a.delta_t_c)[0];
        setSelectedCellId((prev) => prev ?? hottest?.id ?? data.cells[0]?.id ?? null);
        setPlacements({});
        setAfterStates(null);
        setOptResult(null);
        setCompareMode('after');
        setLayer((prev) => (prev === 'plan' ? 'temp' : prev));
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : 'Could not load Connaught Place grid data.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [scenario]);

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

  const liveSummary = useMemo(() => {
    if (!grid) return null;
    if (!afterStates || compareMode === 'before') return grid.summary;
    const vals = Object.values(afterStates);
    const peak = Math.max(...vals.map((v) => v.predicted_temp_c));
    const mean = vals.reduce((acc, v) => acc + v.predicted_temp_c, 0) / vals.length;
    const hr = vals.filter((v) => v.risk_level === 'High' || v.risk_level === 'Extreme').length;
    return {
      ...grid.summary,
      peak_temp_c: peak,
      mean_temp_c: mean,
      high_risk_cells: hr,
    };
  }, [grid, afterStates, compareMode]);

  // Diurnal 24h heat curve sparkline reflecting the active scenario
  const sparkPath = useMemo(() => {
    const base = scenario === 'summer' ? 35 : scenario === 'plus3h' ? 16 : 14;
    const amp = scenario === 'summer' ? 10.5 : 8.2;
    const pts: string[] = [];
    const fillPts: string[] = [];
    for (let i = 0; i <= 24; i += 2) {
      const wave = 0.5 - 0.5 * Math.cos(((i - 4) / 24) * 2 * Math.PI);
      const t = base + amp * wave;
      const x = (i / 24) * 300;
      const y = 32 - ((t - base) / Math.max(1, amp)) * 26;
      pts.push(`${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`);
      fillPts.push(`${x.toFixed(1)},${y.toFixed(1)}`);
    }
    const markerHour = grid ? Math.max(0, Math.min(24, grid.weather.hour_local)) : 14.5;
    const mw = 0.5 - 0.5 * Math.cos(((markerHour - 4) / 24) * 2 * Math.PI);
    const mx = (markerHour / 24) * 300;
    const my = 32 - mw * 26;
    return {
      line: pts.join(' '),
      area: `M0,34 L${fillPts.join(' L')} L300,34 Z`,
      mx,
      my,
    };
  }, [scenario, grid]);

  const priorityItems = useMemo(() => {
    if (!grid) return [];
    if (optResult && optResult.actions.length > 0) {
      return optResult.actions.slice(0, 5).map((a, idx) => {
        const cell = cellById.get(a.cell_id);
        return {
          rank: idx + 1,
          cellId: a.cell_id,
          zoneName: cell?.zone_name ?? a.cell_id,
          kind: a.intervention,
          actionLabel:
            a.intervention === 'tree'
              ? 'Street trees'
              : a.intervention === 'cool_roof'
                ? 'Cool roof'
                : 'Pocket park',
          drop: a.direct_cooling_c,
          cost: a.cost_inr,
        };
      });
    }
    return [...grid.cells]
      .sort((a, b) => b.risk_score - a.risk_score)
      .slice(0, 5)
      .map((cell, idx) => {
        const recKind: InterventionKind =
          cell.building_density >= 0.36 ? 'cool_roof' : cell.exposure_weight >= 0.72 ? 'pocket_park' : 'tree';
        return {
          rank: idx + 1,
          cellId: cell.id,
          zoneName: cell.zone_name,
          kind: recKind,
          actionLabel:
            recKind === 'tree'
              ? 'Suggest trees'
              : recKind === 'cool_roof'
                ? 'Suggest cool roof'
                : 'Suggest park',
          drop: cell.cooling_potential[recKind],
          cost: recKind === 'tree' ? 12000 : recKind === 'cool_roof' ? 18000 : 35000,
        };
      });
  }, [grid, optResult, cellById]);

  async function handleOptimize() {
    if (!grid) return;
    setBusy(true);
    setError(null);
    try {
      const res = await postOptimize(scenario, budgetInr, {}, balancedMix);
      setOptResult(res);
      setPlacements(res.placements);
      setAfterStates(res.cells_after);
      setCompareMode('after');
      setLayer('plan');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to run optimizer. Check that the backend API is running.');
    } finally {
      setBusy(false);
    }
  }

  async function handleToggleIntervention(kind: InterventionKind) {
    if (!grid || !selectedCell) return;
    setBusy(true);
    setError(null);
    const nextPlacements = { ...placements };
    if (nextPlacements[selectedCell.id] === kind) {
      delete nextPlacements[selectedCell.id];
    } else {
      nextPlacements[selectedCell.id] = kind;
    }
    try {
      if (Object.keys(nextPlacements).length === 0) {
        setPlacements({});
        setAfterStates(null);
        setOptResult(null);
        setCompareMode('after');
      } else {
        const res = await postPredict(scenario, nextPlacements);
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

  function handleReset() {
    setPlacements({});
    setAfterStates(null);
    setOptResult(null);
    setCompareMode('after');
    if (layer === 'plan') setLayer('temp');
  }

  function handleExportCsv() {
    if (!grid) return;
    const entries = optResult
      ? optResult.actions
      : Object.entries(placements).map(([cell_id, intervention]) => {
          const c = cellById.get(cell_id);
          return {
            cell_id,
            intervention,
            label: intervention === 'tree' ? 'Street Trees' : intervention === 'cool_roof' ? 'Cool Roof' : 'Pocket Park',
            cost_inr: intervention === 'tree' ? 12000 : intervention === 'cool_roof' ? 18000 : 35000,
            direct_cooling_c: c ? c.cooling_potential[intervention] : 0,
          };
        });
    if (entries.length === 0) return;

    const header = 'Rank,Zone Name,Action,Latitude,Longitude,Paved %,Green %,Est Cooling C,Cost INR,Deployment Hint\n';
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
          a.direct_cooling_c.toFixed(2),
          a.cost_inr,
          `"${(c?.best_action_hint ?? '').replace(/"/g, "'")}"`,
        ].join(',');
      })
      .join('\n');

    const blob = new Blob([header + body], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `EcoPulse_CP_${scenario}_Cooling_Plan.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }

  if (loading && !grid) {
    return <div className="loading-screen">Loading Connaught Place Heat Atlas...</div>;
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
          <span className="location-label">
            <MapPin size={13} /> Connaught Place, New Delhi
          </span>
        </div>

        <nav className="view-tabs" aria-label="Primary views">
          <button
            type="button"
            className={`view-tab ${view === 'map' ? 'is-active' : ''}`}
            onClick={() => setView('map')}
          >
            <MapIcon size={14} /> Heat Atlas
          </button>
          <button
            type="button"
            className={`view-tab ${view === 'guide' ? 'is-active' : ''}`}
            onClick={() => setView('guide')}
          >
            <BookOpen size={14} /> Planting Guide
          </button>
          <button
            type="button"
            className={`view-tab ${view === 'models' ? 'is-active' : ''}`}
            onClick={() => setView('models')}
          >
            <BarChart3 size={14} /> ML & Data
          </button>
        </nav>

        <div className="topbar-right">
          <div className="segmented" aria-label="Weather scenario">
            <button
              type="button"
              className={`seg-btn ${scenario === 'live' ? 'is-active' : ''}`}
              onClick={() => setScenario('live')}
            >
              Live
            </button>
            <button
              type="button"
              className={`seg-btn ${scenario === 'plus3h' ? 'is-active' : ''}`}
              onClick={() => setScenario('plus3h')}
            >
              +3h
            </button>
            <button
              type="button"
              className={`seg-btn is-peak ${scenario === 'summer' ? 'is-active' : ''}`}
              onClick={() => setScenario('summer')}
            >
              Peak 43°C
            </button>
          </div>
          <span className="live-indicator">
            <span className="live-dot" />
            {grid?.weather_mode === 'live' ? 'Live' : 'Cached'}
          </span>
          <button
            type="button"
            className="theme-toggle"
            onClick={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
            aria-label={theme === 'dark' ? 'Switch to daylight mode' : 'Switch to midnight radar mode'}
            title={theme === 'dark' ? 'Switch to daylight mode' : 'Switch to midnight radar mode'}
          >
            {theme === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
          </button>
          <button type="button" className="btn-primary" onClick={handleExportCsv} disabled={!hasPlan}>
            <Download size={13} /> Export CSV
          </button>
        </div>
      </header>

      {view === 'map' && grid && liveSummary && (
        <main className="map-stage">
          <aside className="floating-rail" aria-label="Cooling controls">
            <div className="rail-scroll">
              {error && (
                <div className="rail-section">
                  <div className="error-banner">{error}</div>
                </div>
              )}

              <section className="rail-section">
                <div className="hero-temp-row">
                  <div className="hero-temp-figure">
                    <span className={`hero-temp-num ${liveSummary.peak_temp_c >= 40 ? 'is-hot' : ''}`}>
                      <AnimatedNumber value={liveSummary.peak_temp_c} decimals={1} />
                    </span>
                    <span className="hero-temp-unit">°C</span>
                  </div>
                  <div className="hero-meta-stack">
                    <span className="hero-meta-line">{compareMode === 'before' && hasPlan ? 'Baseline peak' : 'Peak block temp'}</span>
                    <span className="hero-meta-line">RH {grid.weather.rh_pct.toFixed(0)}% · {grid.weather.wind_kmh.toFixed(1)} km/h</span>
                  </div>
                </div>
                <p className="hero-caption">
                  Each tile covers a 150m x 150m block of Connaught Place. Click any block to inspect concrete density and test cooling.
                </p>
                <div className="inline-stats">
                  <div>
                    <div className="inline-stat-k">CP Average</div>
                    <div className="inline-stat-v">
                      <AnimatedNumber value={liveSummary.mean_temp_c} decimals={1} suffix="°C" />
                    </div>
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
                    <span>24h thermal curve</span>
                    <span className="mono-val">{grid.weather.time_label}</span>
                  </div>
                  <svg
                    key={scenario}
                    className="spark-svg"
                    viewBox="0 0 300 38"
                    preserveAspectRatio="none"
                    aria-hidden="true"
                  >
                    <path d={sparkPath.area} fill="var(--spark-fill)" />
                    <path
                      className="spark-line"
                      d={sparkPath.line}
                      fill="none"
                      stroke="var(--accent)"
                      strokeWidth="2"
                      strokeLinecap="round"
                    />
                    <circle
                      className="spark-dot"
                      cx={sparkPath.mx}
                      cy={sparkPath.my}
                      r="4.2"
                      fill="var(--thermal-extreme)"
                      stroke="var(--bg-surface)"
                      strokeWidth="1.8"
                    />
                  </svg>
                </div>
              </section>

              <section className="rail-section">
                <div className="section-head-row">
                  <h2 className="section-title">Cooling budget optimizer</h2>
                  <span className="mono-readout">{formatInr(budgetInr)}</span>
                </div>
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
                <label className="toggle-line">
                  <input
                    type="checkbox"
                    checked={balancedMix}
                    onChange={(e) => setBalancedMix(e.target.checked)}
                  />
                  <span>Mix trees, cool roofs, and pocket parks</span>
                </label>
                <div className="btn-pair">
                  <button type="button" className="btn-primary btn-full" onClick={handleOptimize} disabled={busy}>
                    <Sparkles size={14} />
                    {busy ? 'Computing plan...' : 'Generate cooling plan'}
                  </button>
                  <button type="button" className="btn-ghost btn-icon-sq" onClick={handleReset} title="Clear plan" aria-label="Clear plan">
                    <RotateCcw size={15} />
                  </button>
                </div>

                {optResult && (
                  <div className="plan-outcome">
                    <div className="outcome-top">
                      <div>
                        <div className="outcome-metric-label">Avg cooling</div>
                        <div className="outcome-metric-val">
                          <AnimatedNumber value={optResult.impact.mean_temp_drop_c} decimals={2} prefix="-" suffix="°C" />
                        </div>
                      </div>
                      <div>
                        <div className="outcome-metric-label">Exposure cut</div>
                        <div className="outcome-metric-val is-right">
                          <AnimatedNumber value={optResult.impact.exposure_reduction_pct} decimals={1} suffix="%" />
                        </div>
                      </div>
                    </div>
                    <div className="outcome-counts">
                      <span className="outcome-count-item"><Trees size={12} /> {optResult.counts.tree} trees</span>
                      <span className="outcome-count-item"><Building2 size={12} /> {optResult.counts.cool_roof} roofs</span>
                      <span className="outcome-count-item"><Leaf size={12} /> {optResult.counts.pocket_park} parks</span>
                    </div>
                  </div>
                )}
              </section>

              <section className="rail-section">
                <div className="section-head-row">
                  <h2 className="section-title">{optResult ? 'Priority deployments' : 'Hottest blocks'}</h2>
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
                          {item.kind === 'tree' ? <Trees size={11} /> : item.kind === 'cool_roof' ? <Building2 size={11} /> : <Leaf size={11} />}
                          {item.actionLabel}
                        </div>
                      </div>
                      <div className="priority-row-right">
                        <div className="priority-drop">-{item.drop.toFixed(2)}°C</div>
                        <div className="priority-cost">₹{(item.cost / 1000).toFixed(0)}k</div>
                      </div>
                    </button>
                  ))}
                </div>
              </section>
            </div>
          </aside>

          <ThermalMap
            bbox={grid.bbox}
            cells={grid.cells}
            afterStates={afterStates}
            placements={placements}
            layer={layer}
            onChangeLayer={setLayer}
            basemap={basemap}
            onChangeBasemap={setBasemap}
            theme={theme}
            compareMode={compareMode}
            onChangeCompareMode={setCompareMode}
            selectedCell={selectedCell}
            drawerOpen={drawerOpen}
            onCloseDrawer={() => setDrawerOpen(false)}
            focusToken={focusToken}
            onSelectCell={handleSelectCell}
            onToggleIntervention={handleToggleIntervention}
            busy={busy}
            ambientTempC={grid.summary.ambient_temp_c}
          />
        </main>
      )}

      {view === 'guide' && grid && (
        <PlantingGuideView
          cells={grid.cells}
          howToDeploy={grid.how_to_deploy}
          optResult={optResult}
          placements={placements}
          onFocusCell={handleFocusCell}
          onExportCsv={handleExportCsv}
          onRunOptimizer={() => {
            setView('map');
            void handleOptimize();
          }}
        />
      )}

      {view === 'models' && <BenchmarkView models={models} grid={grid} />}
    </div>
  );
}
