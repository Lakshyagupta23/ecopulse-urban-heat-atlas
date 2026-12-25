import { X } from 'lucide-react';
import type { ModelsResponse } from '../types';

interface ModelDrawerProps {
  data: ModelsResponse | null;
  onClose: () => void;
}

export default function ModelDrawer({ data, onClose }: ModelDrawerProps) {
  if (!data) return null;
  const maxPct = Math.max(1, ...data.feature_importance.map((f) => f.importance_pct));

  return (
    <div className="drawer-backdrop" onClick={onClose} role="dialog" aria-modal="true">
      <div className="drawer-panel" onClick={(e) => e.stopPropagation()}>
        <div className="drawer-header">
          <div>
            <h2 className="drawer-title">ML Benchmark & Data Provenance</h2>
            <div className="brand-subtitle">
              {data.dataset_rows.toLocaleString()} spatiotemporal samples across {data.grid_cells_used} real CP cells
            </div>
          </div>
          <button type="button" className="outline-btn" onClick={onClose} aria-label="Close panel">
            <X size={15} /> Close
          </button>
        </div>

        <div className="drawer-body">
          <section className="panel-section">
            <div className="section-head">
              <span className="section-title">Validation Benchmark (Holdout 20%)</span>
              <span className="section-meta">Served: {data.best_model_name}</span>
            </div>
            <table className="metrics-table">
              <thead>
                <tr>
                  <th>Model</th>
                  <th>MAE (°C)</th>
                  <th>RMSE (°C)</th>
                  <th>R²</th>
                  <th>Infer (ms)</th>
                </tr>
              </thead>
              <tbody>
                {data.models.map((m) => (
                  <tr key={m.name} className={m.name === data.best_model_name ? 'is-best' : ''}>
                    <td>{m.name}</td>
                    <td className="mono-val">{m.mae_c.toFixed(4)}</td>
                    <td className="mono-val">{m.rmse_c.toFixed(4)}</td>
                    <td className="mono-val">{m.r2.toFixed(4)}</td>
                    <td className="mono-val">{m.val_inference_ms.toFixed(1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          <section className="panel-section">
            <div className="section-head">
              <span className="section-title">Permutation Feature Importance</span>
              <span className="section-meta">% share of MAE impact</span>
            </div>
            <div className="fi-list">
              {data.feature_importance.slice(0, 9).map((item) => {
                const widthPct = Math.max(2, (item.importance_pct / maxPct) * 100);
                return (
                  <div key={item.feature} className="fi-row">
                    <span className="fi-name">{item.feature}</span>
                    <svg className="fi-svg" viewBox="0 0 100 10" preserveAspectRatio="none">
                      <rect x="0" y="0" width="100" height="10" rx="5" fill="#e6e2d8" />
                      <rect x="0" y="0" width={widthPct} height="10" rx="5" fill="#1b6b5f" />
                    </svg>
                    <span className="fi-pct">{item.importance_pct.toFixed(1)}%</span>
                  </div>
                );
              })}
            </div>
          </section>

          <section className="provenance-card">
            <div className="section-title">Data Transparency & Scientific Honesty</div>
            <p><strong>Real live/cached inputs:</strong></p>
            <ul>
              {data.provenance.real_inputs.map((src) => (
                <li key={src}>{src}</li>
              ))}
            </ul>
            <p><strong>Target label disclosure:</strong> {data.provenance.target_label_note}</p>
          </section>
        </div>
      </div>
    </div>
  );
}
