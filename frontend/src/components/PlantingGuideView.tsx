import { useMemo, useState } from 'react';
import { Download, MapPin, Search } from 'lucide-react';
import { formatMetricValue, INTERVENTION_META, MODE_CONFIG, MODE_ORDER } from '../modeConfig';
import InterventionIcon from './InterventionIcon';
import type { DeployGuideItem, GridCell, InterventionKind, OptimizeResponse, PlanMode } from '../types';

interface PlantingGuideViewProps {
  cityName: string;
  cells: GridCell[];
  howToDeploy: Record<string, DeployGuideItem>;
  optResult: OptimizeResponse | null;
  placements: Record<string, InterventionKind>;
  costMap: Record<InterventionKind, number>;
  initialMode: PlanMode;
  onFocusCell: (cellId: string) => void;
  onExportCsv: () => void;
  onRunOptimizer: (mode: PlanMode) => void;
}

type SortKey = 'impact' | 'cost' | 'paved';

function formatInr(amount: number): string {
  return `₹${(amount / 100000).toFixed(2)}L`;
}

export default function PlantingGuideView({
  cityName,
  cells,
  howToDeploy,
  optResult,
  placements,
  costMap,
  initialMode,
  onFocusCell,
  onExportCsv,
  onRunOptimizer,
}: PlantingGuideViewProps) {
  const [guideMode, setGuideMode] = useState<PlanMode>(initialMode);
  const [query, setQuery] = useState('');
  const [filterKind, setFilterKind] = useState<'all' | InterventionKind>('all');
  const [sortBy, setSortBy] = useState<SortKey>('impact');

  const cellById = useMemo(() => new Map(cells.map((c) => [c.id, c])), [cells]);
  const modeCfg = MODE_CONFIG[guideMode];

  const allEntries = useMemo(() => {
    if (optResult) {
      return optResult.actions.map((a) => ({
        ...a,
        label: INTERVENTION_META[a.intervention]?.label ?? a.label,
        primaryMetric: a.primary_metric ?? INTERVENTION_META[a.intervention]?.primaryMetric ?? 'temp_drop_c',
        primaryValue: a.primary_value ?? a.direct_cooling_c,
      }));
    }
    return Object.entries(placements).map(([cell_id, intervention]) => {
      const cell = cellById.get(cell_id);
      const meta = INTERVENTION_META[intervention];
      const metric = meta?.primaryMetric ?? 'temp_drop_c';
      const val = cell?.intervention_impacts?.[intervention]?.[metric] ?? (cell?.cooling_potential[intervention] ?? 0);
      return {
        cell_id,
        intervention,
        label: meta?.label ?? intervention,
        cost_inr: costMap[intervention] ?? meta?.defaultCost ?? 15000,
        direct_cooling_c: cell?.intervention_impacts?.[intervention]?.temp_drop_c ?? 0,
        primaryMetric: metric,
        primaryValue: val,
      };
    });
  }, [optResult, placements, cellById, costMap]);

  const presentKinds = useMemo(
    () => Array.from(new Set(allEntries.map((e) => e.intervention))) as InterventionKind[],
    [allEntries],
  );

  const rows = useMemo(() => {
    const mapped = allEntries
      .map((a, idx) => ({ ...a, rank: idx + 1, cell: cellById.get(a.cell_id) }))
      .filter((r) => (filterKind === 'all' ? true : r.intervention === filterKind))
      .filter((r) => {
        if (!query.trim()) return true;
        const q = query.toLowerCase();
        return (
          r.cell?.zone_name.toLowerCase().includes(q) ||
          r.label.toLowerCase().includes(q) ||
          r.cell?.best_action_hint.toLowerCase().includes(q)
        );
      });

    if (sortBy === 'cost') mapped.sort((a, b) => a.cost_inr - b.cost_inr);
    else if (sortBy === 'paved') {
      mapped.sort((a, b) => (b.cell?.road_impervious ?? 0) - (a.cell?.road_impervious ?? 0));
    } else {
      mapped.sort((a, b) => b.primaryValue - a.primaryValue);
    }
    return mapped;
  }, [allEntries, cellById, filterKind, query, sortBy]);

  const totalSpent = optResult ? optResult.spent_inr : allEntries.reduce((sum, a) => sum + a.cost_inr, 0);
  const showRoiPanel = Boolean(optResult?.roi_5yr && optResult.roi_5yr.total_5yr_kwh_saved > 0);

  return (
    <div className="page-scroll">
      <div className="page-inner">
        <div className="page-hero">
          <div className="hero-copy">
            <h1 className="page-title">Action Guide & Field Playbook</h1>
            <p className="page-sub">
              Mode-matched field interventions for <strong>{cityName}</strong>. Each hazard has its own engineering actions instead of forcing cool roofs and trees everywhere.
            </p>
          </div>
          <div className="kpi-strip">
            <div className="kpi-strip-item">
              <span className="kpi-strip-label">Planned Sites</span>
              <span className="kpi-strip-val">{allEntries.length}</span>
            </div>
            <div className="kpi-strip-item">
              <span className="kpi-strip-label">Total Budget</span>
              <span className="kpi-strip-val">{formatInr(totalSpent)}</span>
            </div>
            <div className="kpi-strip-item">
              <span className="kpi-strip-label">Active Mode</span>
              <span className="kpi-strip-val is-teal">{optResult?.mode ? MODE_CONFIG[optResult.mode].label : modeCfg.label}</span>
            </div>
            <div className="kpi-strip-item">
              <span className="kpi-strip-label">{optResult?.mode ? MODE_CONFIG[optResult.mode].primaryStatLabel : 'Primary Impact'}</span>
              <span className="kpi-strip-val is-teal">
                {optResult
                  ? optResult.mode === 'flood'
                    ? `-${(optResult.impact.flood_risk_drop_avg ?? 0).toFixed(1)} pts`
                    : optResult.mode === 'combined'
                      ? `-${(optResult.impact.combined_drop_avg ?? 0).toFixed(1)} pts`
                      : optResult.mode === 'health'
                        ? `-${(optResult.impact.mean_hi_drop_c ?? 0).toFixed(2)}°C HI`
                        : optResult.mode === 'ndvi'
                          ? `+${(optResult.impact.mean_ndvi_gain ?? 0).toFixed(3)}`
                          : `-${optResult.impact.mean_temp_drop_c.toFixed(2)}°C`
                  : '-'}
              </span>
            </div>
          </div>
        </div>

        <div className="filter-bar">
          <div className="segmented" role="tablist" aria-label="Playbook mode selector">
            {MODE_ORDER.map((m) => (
              <button
                key={m}
                type="button"
                className={`seg-btn ${guideMode === m ? 'is-active' : ''}`}
                onClick={() => setGuideMode(m)}
              >
                {MODE_CONFIG[m].label}
              </button>
            ))}
          </div>
          <span className="subtle-meta">{modeCfg.hint}</span>
        </div>

        <div className="guide-grid">
          {modeCfg.kinds.map((kind) => {
            const g = howToDeploy[kind];
            const meta = INTERVENTION_META[kind];
            const unitCost = costMap[kind] ?? meta.defaultCost;
            return (
              <article key={kind} className="guide-card">
                <div className="guide-head">
                  <div className="guide-head-left">
                    <div className={`guide-icon-box ${meta.colorClass}`}>
                      <InterventionIcon kind={kind} size={18} />
                    </div>
                    <div>
                      <h2 className="guide-title">{meta.label}</h2>
                      <p className="guide-species">{meta.subtitle}</p>
                    </div>
                  </div>
                  <span className="cost-pill">₹{unitCost.toLocaleString('en-IN')}</span>
                </div>

                <div className="timeline-box">
                  <div className="timeline-labels">
                    <span>{meta.steps[0]}</span>
                    <span>{meta.steps[1]}</span>
                    <strong>{meta.steps[2]}</strong>
                  </div>
                  <div className="timeline-bar">
                    <span className="timeline-seg" />
                    <span className="timeline-seg is-mid" />
                    <span className="timeline-seg is-full" />
                  </div>
                </div>

                {g && (
                  <div className="kv-list">
                    <div className="kv-row">
                      <span className="kv-key">Where</span>
                      <span className="kv-val">{g.where}</span>
                    </div>
                    <div className="kv-row">
                      <span className="kv-key">How</span>
                      <span className="kv-val">{g.how}</span>
                    </div>
                    <div className="kv-row">
                      <span className="kv-key">Maintenance</span>
                      <span className="kv-val">{g.maintenance}</span>
                    </div>
                  </div>
                )}
              </article>
            );
          })}
        </div>

        {showRoiPanel && optResult?.roi_5yr && (
          <div className="roi-panel-card">
            <div className="card-head">
              <div>
                <div className="card-title">5-Year Cooling ROI & Carbon Estimator</div>
                <div className="priority-stats">{optResult.roi_5yr.note}</div>
              </div>
              <span className="cost-pill">Payback ~{optResult.roi_5yr.estimated_payback_years} yrs</span>
            </div>
            <div className="kpi-strip">
              <div className="kpi-strip-item">
                <span className="kpi-strip-label">5-Yr AC Saved</span>
                <span className="kpi-strip-val">{(optResult.roi_5yr.total_5yr_kwh_saved / 1000).toFixed(1)} MWh</span>
              </div>
              <div className="kpi-strip-item">
                <span className="kpi-strip-label">5-Yr Bill Saved</span>
                <span className="kpi-strip-val is-teal">₹{(optResult.roi_5yr.total_5yr_inr_saved / 100000).toFixed(2)}L</span>
              </div>
              <div className="kpi-strip-item">
                <span className="kpi-strip-label">CO₂ Avoided + Captured</span>
                <span className="kpi-strip-val is-teal">{optResult.roi_5yr.total_5yr_co2_tonnes.toFixed(1)} t</span>
              </div>
              <div className="kpi-strip-item">
                <span className="kpi-strip-label">Tariff Baseline</span>
                <span className="kpi-strip-val">₹{optResult.roi_5yr.tariff_inr_per_kwh}/kWh</span>
              </div>
            </div>
            <div className="roi-year-grid">
              {optResult.roi_5yr.yearly.map((yr) => (
                <div key={yr.year} className="roi-year-col">
                  <span className="roi-year-title">Year {yr.year}</span>
                  <span className="roi-year-inr">₹{(yr.inr_saved / 1000).toFixed(0)}k</span>
                  <span className="roi-year-sub">{(yr.kwh_saved / 1000).toFixed(1)} MWh · {(yr.co2_kg / 1000).toFixed(1)}t CO₂</span>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="table-card">
          <div className="filter-bar">
            <div className="table-title-group">
              <span className="card-title">Site-by-Site Deployment Action Plan</span>
              <span className="count-pill">{rows.length} sites</span>
            </div>
            <div className="filter-controls">
              <div className="search-wrap">
                <Search size={13} className="search-icon" />
                <input
                  type="text"
                  className="search-input"
                  placeholder="Search landmark or zone..."
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
              </div>
              {presentKinds.length > 0 && (
                <div className="segmented">
                  <button
                    type="button"
                    className={`seg-btn ${filterKind === 'all' ? 'is-active' : ''}`}
                    onClick={() => setFilterKind('all')}
                  >
                    All
                  </button>
                  {presentKinds.map((k) => (
                    <button
                      key={k}
                      type="button"
                      className={`seg-btn ${filterKind === k ? 'is-active' : ''}`}
                      onClick={() => setFilterKind(k)}
                    >
                      {INTERVENTION_META[k]?.shortLabel ?? k}
                    </button>
                  ))}
                </div>
              )}
              <select
                className="sort-select"
                aria-label="Sort sites"
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as SortKey)}
              >
                <option value="impact">Sort: Primary Impact</option>
                <option value="paved">Sort: Paved %</option>
                <option value="cost">Sort: Cost (Low-High)</option>
              </select>
              <button type="button" className="btn-primary" onClick={onExportCsv} disabled={rows.length === 0}>
                <Download size={13} /> Export CSV
              </button>
            </div>
          </div>

          {rows.length === 0 ? (
            <div className="empty-state">
              <span>No sites selected yet. Generate a {modeCfg.label} plan to populate ranked site recommendations.</span>
              <button type="button" className="btn-primary" onClick={() => onRunOptimizer(guideMode)}>
                Generate {modeCfg.label} plan
              </button>
            </div>
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Rank</th>
                  <th>Landmark & Zone</th>
                  <th>Intervention</th>
                  <th>Primary Impact</th>
                  <th>Cost (INR)</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => {
                  const pavedPct = r.cell ? Math.round(r.cell.road_impervious * 100) : 0;
                  const greenPct = r.cell ? Math.round(r.cell.green_cover * 100) : 0;
                  const greenW = Math.max(4, Math.min(84, (greenPct / Math.max(1, pavedPct + greenPct)) * 84));
                  const meta = INTERVENTION_META[r.intervention];
                  return (
                    <tr key={r.cell_id}>
                      <td className="mono-val">#{i + 1}</td>
                      <td>
                        <div className="zone-cell-name">{r.cell?.zone_name ?? r.cell_id}</div>
                        {r.cell && (
                          <div className="mix-bar-row">
                            <svg className="mix-svg" viewBox="0 0 84 5" preserveAspectRatio="none">
                              <rect x="0" y="0" width="84" height="5" rx="2.5" fill="var(--bar-track)" />
                              <rect className="anim-bar-x" x="0" y="0" width={greenW} height="5" rx="2.5" fill="var(--accent)" />
                            </svg>
                            <span>{pavedPct}% Paved • {greenPct}% Green</span>
                          </div>
                        )}
                      </td>
                      <td>
                        <span className={`priority-badge ${meta?.colorClass ?? 'is-tree'}`}>
                          <InterventionIcon kind={r.intervention} size={11} />
                          {r.label}
                        </span>
                      </td>
                      <td className="cooling-val">{formatMetricValue(r.primaryMetric, r.primaryValue)}</td>
                      <td className="mono-val">₹{r.cost_inr.toLocaleString('en-IN')}</td>
                      <td>
                        <button type="button" className="link-btn" onClick={() => onFocusCell(r.cell_id)}>
                          <MapPin size={12} /> Show on Map
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}
