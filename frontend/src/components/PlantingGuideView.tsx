import { useMemo, useState } from 'react';
import { Building2, Download, Leaf, MapPin, Search, Trees } from 'lucide-react';
import type { DeployGuideItem, GridCell, InterventionKind, OptimizeResponse } from '../types';

interface PlantingGuideViewProps {
  cells: GridCell[];
  howToDeploy: Record<InterventionKind, DeployGuideItem>;
  optResult: OptimizeResponse | null;
  placements: Record<string, InterventionKind>;
  onFocusCell: (cellId: string) => void;
  onExportCsv: () => void;
  onRunOptimizer: () => void;
}

type SortKey = 'impact' | 'cost' | 'paved';

const PLAYBOOK_META: Record<
  InterventionKind,
  {
    name: string;
    subtitle: string;
    costUnit: string;
    steps: [string, string, string];
  }
> = {
  tree: {
    name: 'Street Trees',
    subtitle: 'Native Delhi Neem, Amaltas, Jamun & Peepal',
    costUnit: '₹12,000 / cluster',
    steps: ['Wk 1-4 Planting', 'Yr 2 Canopy', 'Yr 5 Full Shade'],
  },
  cool_roof: {
    name: 'Cool Reflective Roofs',
    subtitle: 'High-Albedo Coating (SRI >= 90)',
    costUnit: '₹18,000 / block',
    steps: ['Wk 1-2 Coat', 'Yr 2 Wash', 'Yr 5 Recoat'],
  },
  pocket_park: {
    name: 'Pocket Parks',
    subtitle: 'De-paved Porous Pavers & Native Shrubs',
    costUnit: '₹35,000 / zone',
    steps: ['Wk 1-6 Build', 'Yr 2 Establish', 'Yr 5 Mature'],
  },
};

function formatInr(amount: number): string {
  return `₹${(amount / 100000).toFixed(2)}L`;
}

export default function PlantingGuideView({
  cells,
  howToDeploy,
  optResult,
  placements,
  onFocusCell,
  onExportCsv,
  onRunOptimizer,
}: PlantingGuideViewProps) {
  const [query, setQuery] = useState('');
  const [filterKind, setFilterKind] = useState<'all' | InterventionKind>('all');
  const [sortBy, setSortBy] = useState<SortKey>('impact');

  const cellById = useMemo(() => new Map(cells.map((c) => [c.id, c])), [cells]);

  const allEntries = useMemo(() => {
    if (optResult) return optResult.actions;
    return Object.entries(placements).map(([cell_id, intervention]) => {
      const cell = cellById.get(cell_id);
      return {
        cell_id,
        intervention,
        label:
          intervention === 'tree'
            ? 'Street Trees'
            : intervention === 'cool_roof'
              ? 'Cool Roof'
              : 'Pocket Park',
        cost_inr: intervention === 'tree' ? 12000 : intervention === 'cool_roof' ? 18000 : 35000,
        direct_cooling_c: cell ? cell.cooling_potential[intervention] : 0,
      };
    });
  }, [optResult, placements, cellById]);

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
      mapped.sort((a, b) => b.direct_cooling_c - a.direct_cooling_c);
    }
    return mapped;
  }, [allEntries, cellById, filterKind, query, sortBy]);

  const totalSpent = optResult
    ? optResult.spent_inr
    : allEntries.reduce((sum, a) => sum + a.cost_inr, 0);

  const icons: Record<InterventionKind, JSX.Element> = {
    tree: <Trees size={18} />,
    cool_roof: <Building2 size={18} />,
    pocket_park: <Leaf size={18} />,
  };

  return (
    <div className="page-scroll">
      <div className="page-inner">
        <div className="page-hero">
          <div className="hero-copy">
            <h1 className="page-title">Planting Guide & Field Action Plan</h1>
            <p className="page-sub">
              Targeted urban cooling playbook for Connaught Place's highest-risk blocks, showing where and how to deploy each intervention.
            </p>
          </div>
          <div className="kpi-strip">
            <div className="kpi-strip-item">
              <span className="kpi-strip-label">Total Sites</span>
              <span className="kpi-strip-val">{allEntries.length}</span>
            </div>
            <div className="kpi-strip-item">
              <span className="kpi-strip-label">Total Budget</span>
              <span className="kpi-strip-val">{formatInr(totalSpent)}</span>
            </div>
            <div className="kpi-strip-item">
              <span className="kpi-strip-label">Expected Avg Cooling</span>
              <span className="kpi-strip-val is-teal">
                {optResult ? `-${optResult.impact.mean_temp_drop_c.toFixed(2)}°C` : '-'}
              </span>
            </div>
            <div className="kpi-strip-item">
              <span className="kpi-strip-label">Exposure Cut</span>
              <span className="kpi-strip-val is-teal">
                {optResult ? `${optResult.impact.exposure_reduction_pct.toFixed(1)}%` : '-'}
              </span>
            </div>
          </div>
        </div>

        <div className="guide-grid">
          {(['tree', 'cool_roof', 'pocket_park'] as InterventionKind[]).map((kind) => {
            const g = howToDeploy[kind];
            const meta = PLAYBOOK_META[kind];
            return (
              <article key={kind} className="guide-card">
                <div className="guide-head">
                  <div className="guide-head-left">
                    <div className={`guide-icon-box is-${kind}`}>{icons[kind]}</div>
                    <div>
                      <h2 className="guide-title">{meta.name}</h2>
                      <p className="guide-species">{meta.subtitle}</p>
                    </div>
                  </div>
                  <span className="cost-pill">{meta.costUnit}</span>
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
              </article>
            );
          })}
        </div>

        {optResult && optResult.roi_5yr && (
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
              <div className="segmented">
                {(['all', 'tree', 'cool_roof', 'pocket_park'] as const).map((k) => (
                  <button
                    key={k}
                    type="button"
                    className={`seg-btn ${filterKind === k ? 'is-active' : ''}`}
                    onClick={() => setFilterKind(k)}
                  >
                    {k === 'all' ? 'All' : k === 'tree' ? 'Street Trees' : k === 'cool_roof' ? 'Cool Roofs' : 'Pocket Parks'}
                  </button>
                ))}
              </div>
              <select
                className="sort-select"
                aria-label="Sort sites"
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as SortKey)}
              >
                <option value="impact">Sort: Impact (-°C)</option>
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
              <span>No cooling sites selected yet. Generate a plan to populate ranked Connaught Place recommendations.</span>
              <button type="button" className="btn-primary" onClick={onRunOptimizer}>
                Generate cooling plan
              </button>
            </div>
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Rank</th>
                  <th>Landmark & Zone</th>
                  <th>Intervention</th>
                  <th>Cooling Delta</th>
                  <th>Cost (INR)</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => {
                  const pavedPct = r.cell ? Math.round(r.cell.road_impervious * 100) : 0;
                  const greenPct = r.cell ? Math.round(r.cell.green_cover * 100) : 0;
                  const greenW = Math.max(4, Math.min(84, (greenPct / Math.max(1, pavedPct + greenPct)) * 84));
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
                        <span className={`priority-badge is-${r.intervention}`}>
                          {r.intervention === 'tree' ? <Trees size={11} /> : r.intervention === 'cool_roof' ? <Building2 size={11} /> : <Leaf size={11} />}
                          {r.label}
                        </span>
                      </td>
                      <td className="cooling-val">-{r.direct_cooling_c.toFixed(2)}°C</td>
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
