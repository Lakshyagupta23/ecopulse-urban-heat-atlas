"""ML training & multi-model benchmark pipeline for EcoPulse.

Trains and compares 4 real models on spatiotemporal data generated from the
REAL Connaught Place 400-cell OSM + Open-Meteo morphology paired with
multi-season Delhi hourly meteorology (winter, spring, extreme May summer,
monsoon, post-monsoon):
1. Ridge Regression (linear baseline)
2. RandomForestRegressor (bagged trees)
3. HistGradientBoostingRegressor (fast gradient boosted trees)
4. PyTorch Residual MLP (neural baseline)

Saves the best-performing model artifact, complete evaluation metrics, and
feature importances to backend/artifacts/.
"""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Dict, List

import joblib
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from physics_model import FEATURE_COLUMNS, build_feature_row, compute_uhi_delta_c

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
GRID_CACHE = DATA_DIR / "cp_grid.json"
DATASET_CSV = DATA_DIR / "training_dataset.csv"


def _season_profiles() -> List[Dict[str, float]]:
    """Representative Delhi diurnal weather profiles across seasons (24h samples)."""
    profiles: List[Dict[str, float]] = []
    configs = [
        # name, t_min, t_max, rh_base, wind_base, solar_peak
        ("winter_dec", 8.5, 22.5, 68.0, 5.2, 540.0),
        ("spring_mar", 17.0, 32.0, 44.0, 7.8, 790.0),
        ("summer_may", 29.0, 43.5, 26.0, 6.2, 920.0),
        ("pre_monsoon", 28.0, 40.5, 48.0, 8.5, 840.0),
        ("monsoon_aug", 26.5, 34.0, 78.0, 9.5, 620.0),
        ("autumn_oct", 19.5, 33.5, 52.0, 5.0, 730.0),
    ]
    for season_name, t_min, t_max, rh_base, wind_base, solar_peak in configs:
        for h in (0, 2, 4, 6, 8, 10, 12, 13.5, 15, 16.5, 18, 20, 22):
            temp_wave = 0.5 - 0.5 * math.cos(((h - 4.0) / 24.0) * 2.0 * math.pi)
            temp_c = t_min + (t_max - t_min) * temp_wave
            prev_h = (h - 1.0) % 24.0
            solar = max(0.0, solar_peak * math.sin(((h - 6.0) / 12.0) * math.pi)) if 6.0 <= h <= 18.0 else 0.0
            prev_solar = (
                max(0.0, solar_peak * math.sin(((prev_h - 6.0) / 12.0) * math.pi)) if 6.0 <= prev_h <= 18.0 else 0.0
            )
            rh = max(14.0, min(95.0, rh_base + 14.0 * (1.0 - temp_wave)))
            wind = max(2.2, wind_base + 2.8 * math.sin(((h - 8.0) / 24.0) * 2.0 * math.pi))
            profiles.append(
                {
                    "season": season_name,
                    "hour": float(h),
                    "temp_c": round(temp_c, 2),
                    "rh_pct": round(rh, 1),
                    "wind_kmh": round(wind, 2),
                    "solar_wm2": round(solar, 1),
                    "prev_solar_wm2": round(prev_solar, 1),
                }
            )
    return profiles


def build_training_dataframe(cells: List[Dict], seed: int = 42) -> pd.DataFrame:
    """Create reproducible spatiotemporal training dataset over real CP cells."""
    rng = np.random.default_rng(seed)
    profiles = _season_profiles()
    rows: List[Dict[str, float | str]] = []

    # Sample 120 real CP cells per weather profile -> 9,360 rows (fast, rich coverage)
    for prof in profiles:
        chosen = rng.choice(len(cells), size=min(120, len(cells)), replace=False)
        for ci in chosen:
            cell = cells[int(ci)]
            feat = build_feature_row(
                cell=cell,
                temp_c=float(prof["temp_c"]),
                rh_pct=float(prof["rh_pct"]),
                wind_kmh=float(prof["wind_kmh"]),
                solar_wm2=float(prof["solar_wm2"]),
                hour_local=float(prof["hour"]),
                prev_solar_wm2=float(prof["prev_solar_wm2"]),
            )
            clean_delta = compute_uhi_delta_c(
                cell=cell,
                temp_c=float(prof["temp_c"]),
                rh_pct=float(prof["rh_pct"]),
                wind_kmh=float(prof["wind_kmh"]),
                solar_wm2=float(prof["solar_wm2"]),
                hour_local=float(prof["hour"]),
                prev_solar_wm2=float(prof["prev_solar_wm2"]),
            )
            # Add realistic micro-sensor measurement noise (sigma ~ 0.14 deg C)
            noisy_delta = round(clean_delta + float(rng.normal(0.0, 0.14)), 3)
            feat["target_delta_t_c"] = noisy_delta
            feat["cell_id"] = str(cell["id"])
            feat["season"] = str(prof["season"])
            rows.append(feat)

    return pd.DataFrame(rows)


class EcoPulseMLP(nn.Module):
    """Lightweight PyTorch MLP regressor for comparison against tree ensembles."""

    def __init__(self, in_features: int) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(in_features, 64),
            nn.SiLU(),
            nn.Linear(64, 64),
            nn.SiLU(),
            nn.Linear(64, 32),
            nn.SiLU(),
            nn.Linear(32, 1),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x).squeeze(-1)


def _train_pytorch_mlp(
    x_train: np.ndarray,
    y_train: np.ndarray,
    x_val: np.ndarray,
    y_val: np.ndarray,
    seed: int = 42,
) -> Dict[str, float]:
    torch.manual_seed(seed)
    scaler = StandardScaler()
    xt = torch.tensor(scaler.fit_transform(x_train), dtype=torch.float32)
    yt = torch.tensor(y_train, dtype=torch.float32)
    xv = torch.tensor(scaler.transform(x_val), dtype=torch.float32)

    model = EcoPulseMLP(x_train.shape[1])
    opt = torch.optim.Adam(model.parameters(), lr=3e-3, weight_decay=1e-4)
    loss_fn = nn.MSELoss()

    t0 = time.perf_counter()
    batch_size = 256
    n = xt.shape[0]
    for _ in range(32):
        perm = torch.randperm(n)
        for start in range(0, n, batch_size):
            idx = perm[start : start + batch_size]
            opt.zero_grad()
            pred = model(xt[idx])
            loss = loss_fn(pred, yt[idx])
            loss.backward()
            opt.step()
    train_s = time.perf_counter() - t0

    t1 = time.perf_counter()
    with torch.no_grad():
        preds = model(xv).numpy()
    infer_ms = (time.perf_counter() - t1) * 1000.0

    # Save PyTorch weights separately for academic completeness
    torch.save(
        {
            "state_dict": model.state_dict(),
            "mean": scaler.mean_.tolist(),
            "scale": scaler.scale_.tolist(),
            "features": FEATURE_COLUMNS,
        },
        ARTIFACTS_DIR / "ecopulse_mlp.pt",
    )

    return {
        "mae_c": round(float(mean_absolute_error(y_val, preds)), 4),
        "rmse_c": round(float(math.sqrt(mean_squared_error(y_val, preds))), 4),
        "r2": round(float(r2_score(y_val, preds)), 4),
        "train_seconds": round(train_s, 3),
        "val_inference_ms": round(infer_ms, 2),
    }


def train_and_benchmark() -> Dict:
    if not GRID_CACHE.exists():
        raise FileNotFoundError(f"Grid cache missing at {GRID_CACHE}. Run data_pipeline.py first.")

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    grid = json.loads(GRID_CACHE.read_text(encoding="utf-8"))
    cells = grid["cells"]

    df = build_training_dataframe(cells, seed=42)
    df.to_csv(DATASET_CSV, index=False)

    X = df[FEATURE_COLUMNS].values.astype(np.float32)
    y = df["target_delta_t_c"].values.astype(np.float32)

    X_train, X_val, y_train, y_val = train_test_split(X, y, test_size=0.20, random_state=42)

    models = {
        "Ridge Regression (Baseline)": Pipeline(
            [("scaler", StandardScaler()), ("model", Ridge(alpha=1.0))]
        ),
        "Random Forest Regressor": RandomForestRegressor(
            n_estimators=120, max_depth=16, min_samples_leaf=2, n_jobs=-1, random_state=42
        ),
        "HistGradientBoosting": HistGradientBoostingRegressor(
            max_iter=260, learning_rate=0.06, max_depth=8, l2_regularization=0.1, random_state=42
        ),
    }

    results: List[Dict] = []
    fitted: Dict[str, object] = {}

    for name, est in models.items():
        t0 = time.perf_counter()
        est.fit(X_train, y_train)
        train_s = time.perf_counter() - t0

        t1 = time.perf_counter()
        preds = est.predict(X_val)
        infer_ms = (time.perf_counter() - t1) * 1000.0

        mae = float(mean_absolute_error(y_val, preds))
        rmse = float(math.sqrt(mean_squared_error(y_val, preds)))
        r2 = float(r2_score(y_val, preds))

        results.append(
            {
                "name": name,
                "family": "Linear" if "Ridge" in name else "Tree Ensemble",
                "mae_c": round(mae, 4),
                "rmse_c": round(rmse, 4),
                "r2": round(r2, 4),
                "train_seconds": round(train_s, 3),
                "val_inference_ms": round(infer_ms, 2),
            }
        )
        fitted[name] = est

    # Benchmark PyTorch MLP as deep learning comparator
    mlp_metrics = _train_pytorch_mlp(X_train, y_train, X_val, y_val, seed=42)
    results.append(
        {
            "name": "PyTorch MLP Regressor",
            "family": "Neural Network",
            **mlp_metrics,
        }
    )

    # Select best scikit-learn model for fast production serving
    best_sklearn = min(
        (r for r in results if r["name"] in fitted),
        key=lambda r: r["rmse_c"],
    )
    best_name = str(best_sklearn["name"])
    best_model = fitted[best_name]
    joblib.dump(best_model, ARTIFACTS_DIR / "best_model.joblib")

    # Compute permutation importance on validation set for explainability
    perm = permutation_importance(
        best_model, X_val, y_val, n_repeats=6, random_state=42, scoring="neg_mean_absolute_error"
    )
    importances_raw = np.maximum(0.0, perm.importances_mean)
    total = float(importances_raw.sum()) or 1.0
    feat_imp = [
        {
            "feature": col,
            "importance_pct": round(float(val / total * 100.0), 2),
            "mae_impact_c": round(float(raw), 4),
        }
        for col, val, raw in zip(FEATURE_COLUMNS, importances_raw, perm.importances_mean)
    ]
    feat_imp.sort(key=lambda item: item["importance_pct"], reverse=True)

    payload = {
        "best_model_name": best_name,
        "dataset_rows": int(len(df)),
        "train_rows": int(len(X_train)),
        "val_rows": int(len(X_val)),
        "grid_cells_used": int(len(cells)),
        "features": FEATURE_COLUMNS,
        "provenance": {
            "real_inputs": [
                "OpenStreetMap Overpass API: buildings, roads, parks, green cover, water bodies",
                "Open-Meteo Elevation API: 90m DEM terrain elevation for all 400 CP cells",
                "Open-Meteo Forecast API: live & hourly temp, humidity, wind, shortwave radiation",
            ],
            "target_label_note": (
                "Because New Delhi does not publish a 150m street-level public sensor grid for Connaught Place, "
                "training targets use a literature-grounded urban surface energy-balance proxy calibrated with "
                "albedo, evapotranspiration, urban canyon heat storage, wind flushing, and +3h thermal lag "
                "(plus 0.14 C micro-sensor noise). Municipal IoT sensors or Landsat-9 LST replace this target in production."
            ),
        },
        "models": results,
        "feature_importance": feat_imp,
    }

    (ARTIFACTS_DIR / "model_metrics.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    summary = train_and_benchmark()
    print(f"Trained {summary['dataset_rows']} rows | Best: {summary['best_model_name']}")
    for m in summary["models"]:
        print(f"  - {m['name']}: MAE={m['mae_c']} C, RMSE={m['rmse_c']} C, R2={m['r2']}")
