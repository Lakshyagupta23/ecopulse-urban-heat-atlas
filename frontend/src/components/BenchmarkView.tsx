import { AlertCircle, Building2, Mountain, Route, Satellite, Trees } from 'lucide-react';
import type { GridResponse, ModelsResponse } from '../types';

interface BenchmarkViewProps {
  models: ModelsResponse | null;
  grid: GridResponse | null;
}

function shortModelName(name: string): string {
  return name
    .replace(' (Baseline)', '')
    .replace(' Regressor', '')
    .replace('Regression', 'Reg.');
}

export default function BenchmarkView({ models, grid }: BenchmarkViewProps) {
  if (!models) {
    return (
      <div className="page-scroll">
        <div className="page-inner">
          <p className="page-sub">Loading ML benchmark results...</p>
        </div>
      </div>
    );
  }

  const maxPct = Math.max(1, ...models.feature_importance.map((f) => f.importance_pct));
  const top3Share = models.feature_importance
    .slice(0, 3)
    .reduce((sum, item) => sum + item.importance_pct, 0);

  const maxErr = Math.max(0.24, ...models.models.map((m) => m.rmse_c));
  const chartBottom = 140;
  const chartTop = 18;
  const chartHeight = chartBottom - chartTop;
  const noiseY = chartBottom - (0.14 / maxErr) * chartHeight;
  const sat = models.satellite_lst_benchmark;

  return (
    <div className="page-scroll">
      <div className="page-inner">
        <div className="page-hero">
          <div className="hero-copy">
            <h1 className="page-title">ML Benchmark & Real Satellite Validation</h1>
            <p className="page-sub">
              Multi-city training across <strong>{models.cities_trained ?? 7} Indian cities</strong> ({models.grid_cells_used.toLocaleString()} cells) with <strong>Leave-One-City-Out CV</strong> and a direct observed <strong>Landsat-9 Summer LST</strong> benchmark.
            </p>
          </div>
          <div className="kpi-strip">
            <div className="kpi-strip-item">
              <span className="kpi-strip-label">Air-Temp Rows</span>
              <span className="kpi-strip-val">{models.dataset_rows.toLocaleString()}</span>
            </div>
            <div className="kpi-strip-item">
              <span className="kpi-strip-label">Cities Trained</span>
              <span className="kpi-strip-val">{models.cities_trained ?? 7}</span>
            </div>
            <div className="kpi-strip-item">
              <span className="kpi-strip-label">Real LST Cells</span>
              <span className="kpi-strip-val is-teal">{sat ? sat.rows.toLocaleString() : '-'}</span>
            </div>
            <div className="kpi-strip-item">
              <span className="kpi-strip-label">NDVI Source</span>
              <span className="kpi-strip-val is-teal">{grid?.ndvi_source?.includes('Sentinel-2') ? 'S2 10m' : 'Proxy'}</span>
            </div>
          </div>
        </div>

        {/* Suite A: Multi-City Air-Temp UHI Models */}
        <div className="two-col-grid">
          <div className="table-card">
            <div className="card-head">
              <div>
                <div className="card-title">Suite A: Hourly 2m Air-Temp UHI Models</div>
                <div className="priority-stats">80/20 holdout + Leave-One-City-Out CV (unseen city)</div>
              </div>
              <span className="cost-pill">Metric: °C</span>
            </div>

            <table className="data-table">
              <thead>
                <tr>
                  <th>Model</th>
                  <th>R²</th>
                  <th>RMSE (°C)</th>
                  <th>LOCO R²</th>
                  <th>Infer (ms)</th>
                </tr>
              </thead>
              <tbody>
                {models.models.map((m) => {
                  const isServed = m.name === models.best_model_name;
                  return (
                    <tr key={m.name} className={isServed ? 'is-best' : ''}>
                      <td>
                        {m.name}
                        {isServed && <span className="served-pill">Served Live</span>}
                      </td>
                      <td className="mono-val">{m.r2.toFixed(4)}</td>
                      <td className="mono-val">{m.rmse_c.toFixed(4)}</td>
                      <td className="mono-val">{m.loco_r2 !== undefined ? m.loco_r2.toFixed(4) : '-'}</td>
                      <td className="mono-val">{m.val_inference_ms.toFixed(1)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>

            <div className="chart-box">
              <div className="chart-legend-row">
                <strong>Error Distribution (Lower is Better)</strong>
                <span className="chart-legend-dots">
                  <span><i className="legend-sq is-mae" />MAE (°C)</span>
                  <span><i className="legend-sq is-rmse" />RMSE (°C)</span>
                  <span><i className="legend-sq is-noise" />0.14°C noise floor</span>
                </span>
              </div>
              <svg className="error-chart-svg" viewBox="0 0 520 168" role="img" aria-label="MAE and RMSE comparison chart">
                <line x1="20" y1={noiseY} x2="500" y2={noiseY} stroke="var(--thermal-warm)" strokeWidth="1.2" strokeDasharray="5 4" />
                {models.models.map((m, idx) => {
                  const groupX = 54 + idx * 116;
                  const maeH = Math.max(4, (m.mae_c / maxErr) * chartHeight);
                  const rmseH = Math.max(4, (m.rmse_c / maxErr) * chartHeight);
                  return (
                    <g key={m.name}>
                      <rect className="anim-bar-y" x={groupX} y={chartBottom - maeH} width="24" height={maeH} rx="3" fill="var(--accent)" />
                      <text x={groupX + 12} y={chartBottom - maeH - 4} textAnchor="middle" fontSize="8.5" fill="var(--ink-primary)" fontFamily="JetBrains Mono, monospace">
                        {m.mae_c.toFixed(3)}
                      </text>
                      <rect className="anim-bar-y" x={groupX + 29} y={chartBottom - rmseH} width="24" height={rmseH} rx="3" fill="#38bdf8" />
                      <text x={groupX + 41} y={chartBottom - rmseH - 4} textAnchor="middle" fontSize="8.5" fill="var(--ink-secondary)" fontFamily="JetBrains Mono, monospace">
                        {m.rmse_c.toFixed(3)}
                      </text>
                      <text x={groupX + 26} y="157" textAnchor="middle" fontSize="10" fill="var(--ink-secondary)" fontFamily="Plus Jakarta Sans, sans-serif">
                        {shortModelName(m.name)}
                      </text>
                    </g>
                  );
                })}
                <line x1="20" y1={chartBottom} x2="500" y2={chartBottom} stroke="#ddd8ce" strokeWidth="1" />
              </svg>
            </div>
          </div>

          <div className="table-card">
            <div>
              <div className="card-title">Permutation Feature Importance</div>
              <div className="priority-stats">Share of validation MAE impact across shuffled predictors</div>
            </div>
            <div className="fi-list">
              {models.feature_importance.slice(0, 8).map((item) => {
                const widthPct = Math.max(2, (item.importance_pct / maxPct) * 100);
                return (
                  <div key={item.feature} className="fi-row">
                    <div className="fi-label-row">
                      <span className="fi-name">{item.feature}</span>
                      <span className="fi-pct">{item.importance_pct.toFixed(1)}%</span>
                    </div>
                    <svg className="fi-svg" viewBox="0 0 100 7" preserveAspectRatio="none">
                      <rect x="0" y="0" width="100" height="7" rx="3.5" fill="var(--bar-track)" />
                      <rect className="anim-bar-x" x="0" y="0" width={widthPct} height="7" rx="3.5" fill="var(--accent)" />
                    </svg>
                  </div>
                );
              })}
            </div>
            <div className="fi-summary-foot">
              <span>Top 3 predictors account for</span>
              <strong className="mono-val">{top3Share.toFixed(1)}%</strong>
            </div>
          </div>
        </div>

        {/* Suite B: Direct Real Observed Summer Landsat-9 LST Benchmark (ZERO Proxy!) */}
        {sat && sat.models.length > 0 && (
          <div className="two-col-grid">
            <div className="table-card">
              <div className="card-head">
                <div className="table-title-group">
                  <Satellite size={17} color="var(--accent)" />
                  <div>
                    <div className="card-title">Suite B: Direct Real Landsat-9 Summer LST (Zero Proxy)</div>
                    <div className="priority-stats">Trained purely on {sat.rows.toLocaleString()} observed April-June 30m LST cells across {sat.cities} cities</div>
                  </div>
                </div>
              </div>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Model</th>
                    <th>R²</th>
                    <th>RMSE (°C)</th>
                    <th>Pearson r</th>
                    <th>LOCO RMSE</th>
                  </tr>
                </thead>
                <tbody>
                  {sat.models.map((m) => (
                    <tr key={m.name}>
                      <td>{m.name}</td>
                      <td className="mono-val">{m.r2.toFixed(3)}</td>
                      <td className="mono-val">{m.rmse_c.toFixed(3)}</td>
                      <td className="mono-val">{m.pearson_r >= 0 ? '+' : ''}{m.pearson_r.toFixed(3)}</td>
                      <td className="mono-val">{m.loco_rmse_c.toFixed(3)}°C</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="table-card">
              <div className="card-title">Real Sentinel-2 10m NDVI vs Summer LST Signal</div>
              <div className="priority-stats">Within-city observed correlation (negative r means greener = cooler!)</div>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>City</th>
                    <th>LST Range</th>
                    <th>r(S2, LST)</th>
                    <th>r(OSM, S2)</th>
                  </tr>
                </thead>
                <tbody>
                  {sat.per_city_signal.map((c) => (
                    <tr key={c.city_id}>
                      <td>{c.name}</td>
                      <td className="mono-val">{c.lst_min_c}-{c.lst_max_c}°</td>
                      <td className="cooling-val">{c.r_s2_ndvi_vs_lst >= 0 ? '+' : ''}{c.r_s2_ndvi_vs_lst.toFixed(3)}</td>
                      <td className="mono-val">{c.r_osm_green_vs_s2_ndvi >= 0 ? '+' : ''}{c.r_osm_green_vs_s2_ndvi.toFixed(3)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        <div className="table-card">
          <div className="card-head">
            <div>
              <div className="card-title">Real Data Inventory & Scientific Honesty</div>
              <div className="priority-stats">Verified geospatial layers ingested for {grid?.zone ?? 'the active city'}</div>
            </div>
            <span className="cost-pill">EPSG:4326 • {grid?.cells.length ?? 400} Active Cells</span>
          </div>

          {grid && (
            <div className="inventory-grid">
              <div className="inventory-tile">
                <div>
                  <div className="inventory-num">{grid.sources.counts.buildings.toLocaleString()}</div>
                  <div className="inventory-lbl">OSM Buildings</div>
                </div>
                <Building2 size={20} className="inventory-icon" />
              </div>
              <div className="inventory-tile">
                <div>
                  <div className="inventory-num">{grid.sources.counts.roads.toLocaleString()}</div>
                  <div className="inventory-lbl">Road Segments</div>
                </div>
                <Route size={20} className="inventory-icon" />
              </div>
              <div className="inventory-tile">
                <div>
                  <div className="inventory-num">{grid.sources.counts.green}</div>
                  <div className="inventory-lbl">Green Areas</div>
                </div>
                <Trees size={20} className="inventory-icon" />
              </div>
              <div className="inventory-tile">
                <div>
                  <div className="inventory-num">{grid.cells.length}</div>
                  <div className="inventory-lbl">90m DEM Points</div>
                </div>
                <Mountain size={20} className="inventory-icon" />
              </div>
            </div>
          )}

          <div className="disclosure-box">
            <AlertCircle size={18} className="disclosure-icon" />
            <div>
              <div className="disclosure-title">Dual-Benchmark Disclosure: Air-Temp Proxy vs Real Satellite Targets</div>
              <div>{models.provenance.target_label_note}</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
