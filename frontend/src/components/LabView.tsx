import { useEffect, useState } from 'react';
import { Copy, Satellite, Sparkles } from 'lucide-react';
import {
  fetchGeeScript,
  fetchGeeStatus,
  postCalibrateCsv,
  postFetchGee,
  postPareto,
  type CalibrateResponse,
  type GeeStatus,
  type ParetoPoint,
  type ParetoResponse,
} from '../api';
import { INTERVENTION_META, MODE_CONFIG, MODE_ORDER } from '../modeConfig';
import type { GridCell, InterventionKind, PlanMode, ScenarioId } from '../types';

interface LabViewProps {
  cityId: string;
  cityName: string;
  cells: GridCell[];
  activeMode: PlanMode;
  scenario: ScenarioId;
  hour: number | null;
  budgetInr: number;
  costMap: Record<InterventionKind, number>;
  onApplyParetoPlan: (placements: Record<string, InterventionKind>, mode: PlanMode) => void;
}

function buildCitySampleCsv(cells: GridCell[]): string {
  const sample = [...cells].sort((a, b) => b.risk_score - a.risk_score).slice(0, 5);
  const rows = ['lat,lon,observed_lst_c'];
  for (const c of sample) {
    rows.push(`${c.lat.toFixed(4)},${c.lon.toFixed(4)},${c.predicted_temp_c.toFixed(1)}`);
  }
  return rows.join('\n');
}

function objectiveLabel(mode: PlanMode): string {
  if (mode === 'flood') return 'Flood Drop (pts)';
  if (mode === 'combined') return 'Hazard Drop (pts)';
  if (mode === 'health') return 'Feels-Like Drop (°C)';
  if (mode === 'ndvi') return 'Avg NDVI Gain';
  return 'Exposure Cut (%)';
}

function formatObjValue(mode: PlanMode, val: number): string {
  if (mode === 'flood' || mode === 'combined') return `-${val.toFixed(1)} pts`;
  if (mode === 'health') return `-${val.toFixed(2)}°C`;
  if (mode === 'ndvi') return `+${val.toFixed(3)}`;
  return `-${val.toFixed(1)}%`;
}

export default function LabView({
  cityId,
  cityName,
  cells,
  activeMode,
  scenario,
  hour,
  budgetInr,
  costMap,
  onApplyParetoPlan,
}: LabViewProps) {
  const [paretoMode, setParetoMode] = useState<PlanMode>(activeMode);
  const [pareto, setPareto] = useState<ParetoResponse | null>(null);
  const [selectedPt, setSelectedPt] = useState<ParetoPoint | null>(null);
  const [paretoBusy, setParetoBusy] = useState(false);

  const [geeScript, setGeeScript] = useState<string>('');
  const [geeProjectId, setGeeProjectId] = useState<string>(() => {
    try {
      return localStorage.getItem('ecopulse-gee-project') || '';
    } catch {
      return '';
    }
  });
  const [geeStatus, setGeeStatus] = useState<GeeStatus | null>(null);
  const [geeBusy, setGeeBusy] = useState<boolean>(false);
  const [geeMeta, setGeeMeta] = useState<string>('');
  const [csvText, setCsvText] = useState<string>(() => buildCitySampleCsv(cells));
  const [calResult, setCalResult] = useState<CalibrateResponse | null>(null);
  const [calErr, setCalErr] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  useEffect(() => {
    fetchGeeScript().then((r) => setGeeScript(r.script)).catch(() => {});
    fetchGeeStatus(geeProjectId).then(setGeeStatus).catch(() => {});
  }, [cityId]);

  // Reset CSV preview coordinates to the active city so CP coords never leak onto other cities
  useEffect(() => {
    setCsvText(buildCitySampleCsv(cells));
    setCalResult(null);
    setGeeMeta('');
    setPareto(null);
    setSelectedPt(null);
  }, [cityId]);

  async function runLiveGeeFetch() {
    setGeeBusy(true);
    setCalErr(null);
    setGeeMeta('');
    try {
      try {
        localStorage.setItem('ecopulse-gee-project', geeProjectId.trim());
      } catch {
        // ignore storage errors
      }
      const res = await postFetchGee(cityId, scenario, hour, geeProjectId, false);
      setCsvText(res.csv_text);
      setCalResult(res);
      setGeeMeta(`${res.collection} · ${res.scene_count} scenes (${res.mode}) · ${res.date_window}`);
      fetchGeeStatus(geeProjectId).then(setGeeStatus).catch(() => {});
    } catch (err) {
      setCalErr(err instanceof Error ? err.message : 'Live Earth Engine fetch failed.');
    } finally {
      setGeeBusy(false);
    }
  }

  async function runPareto(targetMode: PlanMode = paretoMode) {
    setParetoBusy(true);
    try {
      const res = await postPareto(cityId, scenario, hour, Math.max(480000, budgetInr), costMap, targetMode);
      setPareto(res);
      const best = res.points.filter((p) => p.pareto_optimal).slice(-1)[0] ?? res.points[0] ?? null;
      setSelectedPt(best);
    } finally {
      setParetoBusy(false);
    }
  }

  async function runCalibration() {
    setCalErr(null);
    try {
      const res = await postCalibrateCsv(cityId, scenario, hour, csvText);
      setCalResult(res);
    } catch (err) {
      setCalErr(err instanceof Error ? err.message : 'Calibration failed.');
    }
  }

  function copySnippet(key: string, text: string) {
    void navigator.clipboard?.writeText(text);
    setCopiedKey(key);
    window.setTimeout(() => setCopiedKey(null), 1500);
  }

  const resMode = pareto?.mode ?? paretoMode;
  const resCfg = MODE_CONFIG[resMode];
  const getObj = (p: ParetoPoint) => p.objective_value ?? p.exposure_reduction_pct;
  const maxCostL = pareto ? Math.max(1, ...pareto.points.map((p) => p.spent_inr / 100000)) * 1.08 : 10;
  const maxObj = pareto ? Math.max(0.05, ...pareto.points.map(getObj)) * 1.15 : 40;
  const toX = (spent: number) => 48 + ((spent / 100000) / maxCostL) * 430;
  const toY = (val: number) => 176 - (val / maxObj) * 146;

  const optimalLine = pareto
    ? pareto.points
        .filter((p) => p.pareto_optimal)
        .map((p) => `${toX(p.spent_inr).toFixed(1)},${toY(getObj(p)).toFixed(1)}`)
        .join(' ')
    : '';

  return (
    <div className="page-scroll">
      <div className="page-inner">
        <div className="page-hero">
          <div className="hero-copy">
            <h1 className="page-title">Optimization & Satellite Calibration</h1>
            <p className="page-sub">
              Mode-aware <strong>Pareto Frontier</strong> budget trade-offs and real <strong>Landsat-9 (30m)</strong> thermal calibration for <strong>{cityName}</strong>.
            </p>
          </div>
          <div className="filter-controls">
            <div className="segmented" role="tablist" aria-label="Pareto mode">
              {MODE_ORDER.map((m) => (
                <button
                  key={m}
                  type="button"
                  className={`seg-btn ${paretoMode === m ? 'is-active' : ''}`}
                  onClick={() => {
                    setParetoMode(m);
                    setPareto(null);
                    setSelectedPt(null);
                  }}
                >
                  {MODE_CONFIG[m].label}
                </button>
              ))}
            </div>
            <button type="button" className="btn-primary" onClick={() => void runPareto(paretoMode)} disabled={paretoBusy}>
              <Sparkles size={14} /> {paretoBusy ? 'Solving...' : `Run ${MODE_CONFIG[paretoMode].label} Pareto`}
            </button>
          </div>
        </div>

        <section className="table-card">
          <div className="card-head">
            <div>
              <div className="card-title">{MODE_CONFIG[paretoMode].label} Pareto Frontier (Cost vs. {objectiveLabel(paretoMode)})</div>
              <div className="priority-stats">Click any dot on the frontier to inspect and load that plan onto the map</div>
            </div>
            {pareto && <span className="cost-pill">{pareto.optimal_count} Pareto-optimal plans</span>}
          </div>

          {!pareto ? (
            <div className="empty-state">
              <span>Sweep budgets and pedestrian-equity weights using {MODE_CONFIG[paretoMode].label} interventions ({MODE_CONFIG[paretoMode].kinds.map((k) => INTERVENTION_META[k].shortLabel).join(', ')}).</span>
              <button type="button" className="btn-primary" onClick={() => void runPareto(paretoMode)} disabled={paretoBusy}>
                Compute frontier
              </button>
            </div>
          ) : (
            <div className="two-col-grid">
              <div className="chart-box">
                <svg className="pareto-svg" viewBox="0 0 510 212" role="img" aria-label="Pareto frontier chart">
                  <line x1="48" y1="176" x2="490" y2="176" stroke="var(--border-strong)" strokeWidth="1" />
                  <line x1="48" y1="22" x2="48" y2="176" stroke="var(--border-strong)" strokeWidth="1" />
                  <text x="270" y="202" textAnchor="middle" fontSize="10" fill="var(--ink-muted)" fontFamily="JetBrains Mono, monospace">
                    Budget Spent (INR Lakhs)
                  </text>
                  <text x="15" y="102" textAnchor="middle" fontSize="10" fill="var(--ink-muted)" fontFamily="JetBrains Mono, monospace" transform="rotate(-90 15 102)">
                    {objectiveLabel(resMode)}
                  </text>
                  {optimalLine && (
                    <polyline fill="none" stroke="var(--accent)" strokeWidth="2.2" strokeDasharray="5 4" points={optimalLine} />
                  )}
                  {pareto.points.map((p) => {
                    const cx = toX(p.spent_inr);
                    const cy = toY(getObj(p));
                    const active = selectedPt?.id === p.id;
                    return (
                      <g key={p.id} className="pareto-node" onClick={() => setSelectedPt(p)}>
                        <circle
                          cx={cx}
                          cy={cy}
                          r={active ? 9 : p.pareto_optimal ? 6.5 : 5}
                          fill={p.pareto_optimal ? 'var(--accent)' : 'var(--ink-muted)'}
                          stroke={active ? '#ffffff' : 'transparent'}
                          strokeWidth={active ? 2.5 : 0}
                        />
                        {active && (
                          <text x={cx} y={cy - 13} textAnchor="middle" fontSize="9.5" fill="var(--ink-primary)" fontFamily="Plus Jakarta Sans, sans-serif" fontWeight="700">
                            {p.label}
                          </text>
                        )}
                      </g>
                    );
                  })}
                </svg>
              </div>

              {selectedPt && (
                <div className="pareto-detail">
                  <div className="card-head">
                    <strong>{selectedPt.label}</strong>
                    <span className={`risk-badge ${selectedPt.pareto_optimal ? 'is-mild' : 'is-moderate'}`}>
                      {selectedPt.pareto_optimal ? 'Pareto Optimal' : 'Trade-off'}
                    </span>
                  </div>
                  <div className="drawer-metrics">
                    <div>
                      <div className="dm-label">Budget</div>
                      <div className="dm-val">₹{(selectedPt.spent_inr / 100000).toFixed(2)}L</div>
                    </div>
                    <div>
                      <div className="dm-label">{objectiveLabel(resMode).split(' (')[0]}</div>
                      <div className="dm-val">{formatObjValue(resMode, getObj(selectedPt))}</div>
                    </div>
                    <div>
                      <div className="dm-label">Air Drop</div>
                      <div className="dm-val">-{selectedPt.mean_temp_drop_c.toFixed(2)}°C</div>
                    </div>
                  </div>
                  <div className="priority-stats">
                    Mix:{' '}
                    {resCfg.kinds.map((k, idx) => (
                      <span key={k}>
                        {idx > 0 ? ' · ' : ''}
                        <strong>{selectedPt.counts[k] ?? 0}</strong> {INTERVENTION_META[k].shortLabel}
                      </span>
                    ))}{' '}
                    · Equity weight {selectedPt.equity_weight.toFixed(1)}
                  </div>
                  <button
                    type="button"
                    className="btn-primary"
                    onClick={() => onApplyParetoPlan(selectedPt.placements, resMode)}
                  >
                    Load this {resCfg.label} plan on Heat Atlas
                  </button>
                </div>
              )}
            </div>
          )}
        </section>

        <section className="table-card">
          <div className="card-head">
            <div className="table-title-group">
              <Satellite size={17} color="var(--accent)" />
              <span className="card-title">Landsat-9 / ECOSTRESS Thermal Calibration</span>
            </div>
            <div className="filter-controls">
              <span className="cost-pill">
                {geeStatus?.authenticated ? 'GEE Auth Ready' : 'Cached Mode'}
              </span>
              <input
                type="text"
                className="search-input"
                placeholder="GCP Project ID (optional)"
                value={geeProjectId}
                onChange={(e) => setGeeProjectId(e.target.value)}
              />
              <button type="button" className="btn-primary" onClick={() => void runLiveGeeFetch()} disabled={geeBusy}>
                {geeBusy ? 'Fetching...' : 'Load Landsat-9'}
              </button>
              <button type="button" className="btn-ghost" onClick={() => void runCalibration()}>
                Fit CSV
              </button>
            </div>
          </div>
          {geeMeta && <div className="flood-line">{geeMeta}</div>}
          <div className="subtle-meta">
            All 7 cached cities load real Landsat-9 data automatically with no project ID needed; enter a GCP Project ID only to force a fresh live GEE fetch for a new city.
          </div>
          <div className="two-col-grid">
            <div>
              <label className="route-label">
                Observed satellite LST CSV for {cityName} (lat,lon,observed_lst_c)
                <textarea
                  className="csv-textarea"
                  rows={7}
                  value={csvText}
                  onChange={(e) => setCsvText(e.target.value)}
                />
              </label>
              {calErr && <div className="error-banner">{calErr}</div>}
              {calResult && (
                <div className="plan-outcome">
                  <div className="outcome-top">
                    <div>
                      <div className="outcome-metric-label">Matched points</div>
                      <div className="outcome-metric-val">{calResult.matched_points}</div>
                    </div>
                    <div>
                      <div className="outcome-metric-label">RMSE before -&gt; after</div>
                      <div className="outcome-metric-val is-right">{calResult.rmse_before_c}° → {calResult.rmse_after_c}°</div>
                    </div>
                  </div>
                  <div className="mono-val subtle-meta">{calResult.formula}</div>
                </div>
              )}
            </div>
            {geeScript && (
              <div className="code-panel">
                <div className="code-head">
                  <span className="mono-val">Google Earth Engine Landsat-9 Export Script</span>
                  <button type="button" className="link-btn" onClick={() => copySnippet('gee', geeScript)}>
                    <Copy size={12} /> {copiedKey === 'gee' ? 'Copied' : 'Copy script'}
                  </button>
                </div>
                <pre className="code-block">{geeScript}</pre>
              </div>
            )}
          </div>
          <p className="subtle-meta">
            Optional hardware telemetry: an authenticated-ready REST ingestion endpoint lives at <code>POST /api/sensors/ingest</code> for future ESP32 + DHT22 field validation (simulated demo UI removed to keep results strictly evidence-backed).
          </p>
        </section>
      </div>
    </div>
  );
}
