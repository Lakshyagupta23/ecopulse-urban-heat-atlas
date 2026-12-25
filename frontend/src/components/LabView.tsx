import { useEffect, useState } from 'react';
import { Copy, Cpu, Radio, Satellite, Sparkles, Trash2 } from 'lucide-react';
import {
  deleteSensors,
  fetchGeeScript,
  fetchGeeStatus,
  fetchSensors,
  postCalibrateCsv,
  postFetchGee,
  postPareto,
  postSeedDemoSensors,
  type CalibrateResponse,
  type GeeStatus,
  type ParetoPoint,
  type ParetoResponse,
  type SensorsResponse,
} from '../api';
import type { InterventionKind, ScenarioId } from '../types';

interface LabViewProps {
  cityId: string;
  cityName: string;
  scenario: ScenarioId;
  hour: number | null;
  budgetInr: number;
  costMap: Record<InterventionKind, number>;
  onApplyParetoPlan: (placements: Record<string, InterventionKind>, label: string) => void;
}

export default function LabView({
  cityId,
  cityName,
  scenario,
  hour,
  budgetInr,
  costMap,
  onApplyParetoPlan,
}: LabViewProps) {
  const [pareto, setPareto] = useState<ParetoResponse | null>(null);
  const [selectedPt, setSelectedPt] = useState<ParetoPoint | null>(null);
  const [paretoBusy, setParetoBusy] = useState(false);

  const [sensors, setSensors] = useState<SensorsResponse | null>(null);
  const [sensorBusy, setSensorBusy] = useState(false);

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
  const [csvText, setCsvText] = useState<string>(
    'lat,lon,observed_lst_c\n28.6328,77.2197,43.2\n28.6315,77.2167,46.4\n28.6296,77.2248,45.8\n28.6272,77.2188,45.3\n28.6271,77.2166,44.7',
  );
  const [calResult, setCalResult] = useState<CalibrateResponse | null>(null);
  const [calErr, setCalErr] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  useEffect(() => {
    fetchSensors(cityId, scenario, hour).then(setSensors).catch(() => {});
    fetchGeeScript().then((r) => setGeeScript(r.script)).catch(() => {});
    fetchGeeStatus(geeProjectId).then(setGeeStatus).catch(() => {});
  }, [cityId, scenario, hour]);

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

  async function runPareto() {
    setParetoBusy(true);
    try {
      const res = await postPareto(cityId, scenario, hour, Math.max(480000, budgetInr), costMap);
      setPareto(res);
      const best = res.points.filter((p) => p.pareto_optimal).slice(-1)[0] ?? res.points[0] ?? null;
      setSelectedPt(best);
    } finally {
      setParetoBusy(false);
    }
  }

  async function seedSensors() {
    setSensorBusy(true);
    try {
      await postSeedDemoSensors(cityId, scenario);
      const res = await fetchSensors(cityId, scenario, hour);
      setSensors(res);
    } finally {
      setSensorBusy(false);
    }
  }

  async function clearAllSensors() {
    setSensorBusy(true);
    try {
      await deleteSensors();
      const res = await fetchSensors(cityId, scenario, hour);
      setSensors(res);
    } finally {
      setSensorBusy(false);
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

  // Pareto SVG coordinate mapping
  const maxCostL = pareto ? Math.max(1, ...pareto.points.map((p) => p.spent_inr / 100000)) * 1.08 : 10;
  const maxExp = pareto ? Math.max(5, ...pareto.points.map((p) => p.exposure_reduction_pct)) * 1.15 : 40;
  const toX = (spent: number) => 48 + ((spent / 100000) / maxCostL) * 430;
  const toY = (exp: number) => 176 - (exp / maxExp) * 146;

  const optimalLine = pareto
    ? pareto.points
        .filter((p) => p.pareto_optimal)
        .map((p) => `${toX(p.spent_inr).toFixed(1)},${toY(p.exposure_reduction_pct).toFixed(1)}`)
        .join(' ')
    : '';

  return (
    <div className="page-scroll">
      <div className="page-inner">
        <div className="page-hero">
          <div className="hero-copy">
            <h1 className="page-title">Research Lab & Calibration</h1>
            <p className="page-sub">
              Multi-objective <strong>Pareto Frontier</strong> optimization, live <strong>ESP32 + DHT22</strong> sensor validation, and <strong>Landsat-9 / ECOSTRESS</strong> calibration tools for {cityName}.
            </p>
          </div>
          <button type="button" className="btn-primary" onClick={() => void runPareto()} disabled={paretoBusy}>
            <Sparkles size={14} /> {paretoBusy ? 'Solving Pareto...' : 'Run Pareto Frontier'}
          </button>
        </div>

        {/* 1. Multi-Objective Pareto Frontier */}
        <section className="table-card">
          <div className="card-head">
            <div>
              <div className="card-title">Multi-Objective Pareto Frontier (Cost vs. Exposure Cut vs. Equity)</div>
              <div className="priority-stats">Click any dot on the frontier to preview and load that exact plan onto the map</div>
            </div>
            {pareto && <span className="cost-pill">{pareto.optimal_count} Pareto-optimal plans</span>}
          </div>

          {!pareto ? (
            <div className="empty-state">
              <span>Sweep budget caps and pedestrian-equity weights to discover non-dominated cooling strategies.</span>
              <button type="button" className="btn-primary" onClick={() => void runPareto()} disabled={paretoBusy}>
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
                    Exposure Cut (%)
                  </text>
                  {optimalLine && (
                    <polyline fill="none" stroke="var(--accent)" strokeWidth="2.2" strokeDasharray="5 4" points={optimalLine} />
                  )}
                  {pareto.points.map((p) => {
                    const cx = toX(p.spent_inr);
                    const cy = toY(p.exposure_reduction_pct);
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
                      <div className="dm-label">Exp. Cut</div>
                      <div className="dm-val">{selectedPt.exposure_reduction_pct.toFixed(1)}%</div>
                    </div>
                    <div>
                      <div className="dm-label">Avg Drop</div>
                      <div className="dm-val">-{selectedPt.mean_temp_drop_c.toFixed(2)}°C</div>
                    </div>
                  </div>
                  <div className="priority-stats">
                    Mix: <strong>{selectedPt.counts.tree}</strong> Trees · <strong>{selectedPt.counts.cool_roof}</strong> Cool Roofs · <strong>{selectedPt.counts.pocket_park}</strong> Pocket Parks · Equity weight {selectedPt.equity_weight.toFixed(1)}
                  </div>
                  <button
                    type="button"
                    className="btn-primary"
                    onClick={() => onApplyParetoPlan(selectedPt.placements, selectedPt.label)}
                  >
                    Load this plan on Heat Atlas
                  </button>
                </div>
              )}
            </div>
          )}
        </section>

        {/* 2. Live ESP32 Street Sensor Validation */}
        <section className="table-card">
          <div className="filter-bar">
            <div className="table-title-group">
              <Radio size={17} color="var(--accent)" />
              <span className="card-title">Live Street-Sensor Validation (ESP32 + DHT22 / BME280)</span>
            </div>
            <div className="filter-controls">
              <button type="button" className="btn-ghost" onClick={() => void seedSensors()} disabled={sensorBusy}>
                <Cpu size={13} /> Seed demo batch
              </button>
              <button type="button" className="btn-ghost" onClick={() => void clearAllSensors()} disabled={sensorBusy}>
                <Trash2 size={13} /> Clear
              </button>
            </div>
          </div>

          {sensors && sensors.count > 0 ? (
            <>
              <div className="kpi-strip">
                <div className="kpi-strip-item">
                  <span className="kpi-strip-label">Active Nodes</span>
                  <span className="kpi-strip-val">{sensors.count}</span>
                </div>
                <div className="kpi-strip-item">
                  <span className="kpi-strip-label">Sensor MAE</span>
                  <span className="kpi-strip-val is-teal">{sensors.mae_c?.toFixed(2)}°C</span>
                </div>
                <div className="kpi-strip-item">
                  <span className="kpi-strip-label">Sensor RMSE</span>
                  <span className="kpi-strip-val">{sensors.rmse_c?.toFixed(2)}°C</span>
                </div>
                <div className="kpi-strip-item">
                  <span className="kpi-strip-label">Mean Bias</span>
                  <span className="kpi-strip-val">{sensors.bias_c !== null ? `${sensors.bias_c >= 0 ? '+' : ''}${sensors.bias_c.toFixed(2)}°C` : '-'}</span>
                </div>
              </div>
              <table className="data-table">
                <thead>
                  <tr><th>Node</th><th>Source</th><th>Observed</th><th>Predicted</th><th>Error</th></tr>
                </thead>
                <tbody>
                  {sensors.readings.map((r) => (
                    <tr key={r.device_id}>
                      <td><strong>{r.name}</strong><div className="priority-stats mono-val">{r.lat.toFixed(4)}, {r.lon.toFixed(4)}</div></td>
                      <td><span className="cost-pill">{r.source === 'simulated_demo' ? 'Simulated Demo' : 'Live Hardware'}</span></td>
                      <td className="mono-val">{r.observed_c.toFixed(2)}°C</td>
                      <td className="mono-val">{r.predicted_c.toFixed(2)}°C</td>
                      <td className="cooling-val">{r.error_c >= 0 ? '+' : ''}{r.error_c.toFixed(2)}°C</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          ) : (
            <p className="priority-stats">
              No sensor readings yet. Flash the ESP32 sketch below to POST live readings to <code>/api/sensors/ingest</code>, or click <strong>Seed demo batch</strong> (clearly labeled simulated) to preview validation metrics.
            </p>
          )}

          {sensors?.firmware_snippet && (
            <div className="code-panel">
              <div className="code-head">
                <span className="mono-val">ESP32 + DHT22 Arduino Firmware (POST /api/sensors/ingest)</span>
                <button type="button" className="link-btn" onClick={() => copySnippet('esp32', sensors.firmware_snippet)}>
                  <Copy size={12} /> {copiedKey === 'esp32' ? 'Copied' : 'Copy code'}
                </button>
              </div>
              <pre className="code-block">{sensors.firmware_snippet}</pre>
            </div>
          )}
        </section>

        {/* 3. Landsat-9 / ECOSTRESS Thermal Calibration */}
        <section className="table-card">
          <div className="card-head">
            <div className="table-title-group">
              <Satellite size={17} color="var(--accent)" />
              <span className="card-title">Landsat-9 / ECOSTRESS Thermal Calibration</span>
            </div>
            <div className="filter-controls">
              <span className="cost-pill">
                {geeStatus?.authenticated ? 'GEE Auth Ready' : 'Auth Pending'}
              </span>
              <input
                type="text"
                className="search-input"
                placeholder="GCP Project ID (e.g. ecopulse-456)"
                value={geeProjectId}
                onChange={(e) => setGeeProjectId(e.target.value)}
              />
              <button type="button" className="btn-primary" onClick={() => void runLiveGeeFetch()} disabled={geeBusy}>
                {geeBusy ? 'Fetching...' : 'Fetch Live Landsat-9'}
              </button>
              <button type="button" className="btn-ghost" onClick={() => void runCalibration()}>
                Fit CSV
              </button>
            </div>
          </div>
          {geeMeta && <div className="flood-line">{geeMeta}</div>}
          <div className="two-col-grid">
            <div>
              <label className="route-label">
                Observed satellite LST CSV (headers: lat,lon,observed_lst_c)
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
        </section>
      </div>
    </div>
  );
}
