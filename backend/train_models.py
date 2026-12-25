"""Multi-city ML training, Leave-One-City-Out CV & Real Landsat-9 LST benchmark.

Trains TWO rigorous benchmarks across all 7 real Indian cities (~2,800 cells):
A) Air-Temp UHI Proxy Models (4 architectures: Ridge, RandomForest,
   HistGradientBoosting, PyTorch MLP) using relative city elevation so the
   model generalizes cleanly from plains (Delhi) to plateaus (Bengaluru/Pune/
   Hyderabad) and hills (Shillong). Reports 80/20 holdout AND Leave-One-City-Out CV.
B) Real Observed Summer Landsat-9 LST Models (ZERO proxy equations!): predicts
   real observed April-June 30m LST directly from OSM morphology, real 10m
   Sentinel-2 NDVI, 90m DEM elevation, and summer ambient temperature. Reports
   80/20 holdout, Pearson r, AND Leave-One-City-Out CV.
"""

from __future__ import annotations

import json
import math
import sys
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
from sklearn.model_selection import GroupKFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent
DATA_DIR = ROOT_DIR / "data"
ARTIFACTS_DIR = BACKEND_DIR / "artifacts"
DATASET_CSV = DATA_DIR / "training_dataset.csv"
LST_DATASET_CSV = DATA_DIR / "satellite_lst_dataset.csv"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from city_presets import get_city_spec, list_city_summaries  # noqa: E402
from physics_model import BASE_ELEVATION_M, FEATURE_COLUMNS, build_feature_row, compute_uhi_delta_c  # noqa: E402

LST_FEATURES = [
    "building_density",
    "road_impervious",
    "green_cover",
    "s2_ndvi",
    "water_proximity",
    "elevation_m",
    "central_canyon_index",
    "city_summer_ambient_c",
]


def _pearson(xs: np.ndarray, ys: np.ndarray) -> float:
    if len(xs) < 3 or np.std(xs) < 1e-8 or np.std(ys) < 1e-8:
        return 0.0
    return float(np.corrcoef(xs, ys)[0, 1])


def _season_profiles() -> List[Dict[str, float]]:
    profiles: List[Dict[str, float]] = []
    configs = [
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


def _load_all_cities() -> List[Dict]:
    items = []
    for s in list_city_summaries():
        cid = str(s["id"])
        spec = get_city_spec(cid)
        if not spec:
            continue
        gp = DATA_DIR / str(spec["grid_file"])
        wp = DATA_DIR / str(spec["weather_file"])
        if not gp.exists() or not wp.exists():
            continue
        g = json.loads(gp.read_text(encoding="utf-8"))
        w = json.loads(wp.read_text(encoding="utf-8"))
        items.append({"city_id": cid, "short_name": str(s["short_name"]), "grid": g, "weather": w})
    return items


def build_multicity_training_df(cities: List[Dict], seed: int = 42) -> pd.DataFrame:
    """Sample real cells from ALL 7 cities with relative within-city elevation."""
    rng = np.random.default_rng(seed)
    profiles = _season_profiles()
    rows: List[Dict[str, float | str]] = []
    per_city_per_prof = 35  # 7 * 78 * 35 = 19,110 rows!

    for entry in cities:
        cid = entry["city_id"]
        cells = entry["grid"]["cells"]
        mean_elev = sum(float(c["elevation_m"]) for c in cells) / max(1, len(cells))
        for prof in profiles:
            chosen = rng.choice(len(cells), size=min(per_city_per_prof, len(cells)), replace=False)
            for ci in chosen:
                raw_c = cells[int(ci)]
                shifted = {
                    **raw_c,
                    "elevation_m": BASE_ELEVATION_M + (float(raw_c["elevation_m"]) - mean_elev),
                }
                feat = build_feature_row(
                    cell=shifted,
                    temp_c=float(prof["temp_c"]),
                    rh_pct=float(prof["rh_pct"]),
                    wind_kmh=float(prof["wind_kmh"]),
                    solar_wm2=float(prof["solar_wm2"]),
                    hour_local=float(prof["hour"]),
                    prev_solar_wm2=float(prof["prev_solar_wm2"]),
                )
                clean_delta = compute_uhi_delta_c(
                    cell=shifted,
                    temp_c=float(prof["temp_c"]),
                    rh_pct=float(prof["rh_pct"]),
                    wind_kmh=float(prof["wind_kmh"]),
                    solar_wm2=float(prof["solar_wm2"]),
                    hour_local=float(prof["hour"]),
                    prev_solar_wm2=float(prof["prev_solar_wm2"]),
                )
                feat["target_delta_t_c"] = round(clean_delta + float(rng.normal(0.0, 0.14)), 3)
                feat["city_id"] = cid
                feat["cell_id"] = str(raw_c["id"])
                feat["season"] = str(prof["season"])
                rows.append(feat)
    return pd.DataFrame(rows)


def build_real_satellite_lst_df(cities: List[Dict]) -> pd.DataFrame:
    """Build 100% real-observed summer Landsat-9 LST + Sentinel-2 NDVI dataset."""
    rows: List[Dict[str, float | str]] = []
    for entry in cities:
        cid = entry["city_id"]
        cells = entry["grid"]["cells"]
        ambient = float(entry["weather"]["scenarios"]["summer"]["temp_c"])
        for c in cells:
            lst = c.get("summer_lst_c")
            ndv = c.get("s2_ndvi")
            if lst is None or ndv is None:
                continue
            lst_f = float(lst)
            # Filter cloud-edge cold contamination in hill scenes
            if lst_f < max(16.0, ambient - 12.0) or lst_f > ambient + 16.0:
                continue
            rows.append(
                {
                    "city_id": cid,
                    "cell_id": str(c["id"]),
                    "building_density": float(c["building_density"]),
                    "road_impervious": float(c["road_impervious"]),
                    "green_cover": float(c["green_cover"]),
                    "s2_ndvi": float(ndv),
                    "water_proximity": float(c["water_proximity"]),
                    "elevation_m": float(c["elevation_m"]),
                    "central_canyon_index": float(c["central_canyon_index"]),
                    "city_summer_ambient_c": ambient,
                    "observed_lst_c": lst_f,
                }
            )
    return pd.DataFrame(rows)


class EcoPulseMLP(nn.Module):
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


def _train_pytorch_mlp(x_tr: np.ndarray, y_tr: np.ndarray, x_va: np.ndarray, y_va: np.ndarray, seed: int = 42) -> Dict[str, float]:
    torch.manual_seed(seed)
    scaler = StandardScaler()
    xt = torch.tensor(scaler.fit_transform(x_tr), dtype=torch.float32)
    yt = torch.tensor(y_tr, dtype=torch.float32)
    xv = torch.tensor(scaler.transform(x_va), dtype=torch.float32)

    model = EcoPulseMLP(x_tr.shape[1])
    opt = torch.optim.Adam(model.parameters(), lr=3e-3, weight_decay=1e-4)
    loss_fn = nn.MSELoss()

    t0 = time.perf_counter()
    bs = 512
    for _ in range(28):
        perm = torch.randperm(xt.shape[0])
        for start in range(0, xt.shape[0], bs):
            idx = perm[start : start + bs]
            opt.zero_grad()
            loss = loss_fn(model(xt[idx]), yt[idx])
            loss.backward()
            opt.step()
    train_s = time.perf_counter() - t0

    t1 = time.perf_counter()
    with torch.no_grad():
        preds = model(xv).numpy()
    infer_ms = (time.perf_counter() - t1) * 1000.0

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
        "mae_c": round(float(mean_absolute_error(y_va, preds)), 4),
        "rmse_c": round(float(math.sqrt(mean_squared_error(y_va, preds))), 4),
        "r2": round(float(r2_score(y_va, preds)), 4),
        "train_seconds": round(train_s, 3),
        "val_inference_ms": round(infer_ms, 2),
    }


def _evaluate_loco(factory, X: np.ndarray, y: np.ndarray, groups: np.ndarray) -> Dict[str, float]:
    n_splits = min(7, len(np.unique(groups)))
    gkf = GroupKFold(n_splits=n_splits)
    preds_all = np.zeros_like(y)
    for tr_idx, va_idx in gkf.split(X, y, groups):
        est = factory()
        est.fit(X[tr_idx], y[tr_idx])
        preds_all[va_idx] = est.predict(X[va_idx])
    return {
        "loco_mae_c": round(float(mean_absolute_error(y, preds_all)), 4),
        "loco_rmse_c": round(float(math.sqrt(mean_squared_error(y, preds_all))), 4),
        "loco_r2": round(float(r2_score(y, preds_all)), 4),
        "loco_pearson_r": round(_pearson(y, preds_all), 3),
    }


def train_and_benchmark() -> Dict:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    cities = _load_all_cities()
    print(f"Loaded {len(cities)} cities: {[c['city_id'] for c in cities]}", flush=True)

    # ===== SUITE A: Multi-City Air-Temp UHI Models =====
    df = build_multicity_training_df(cities, seed=42)
    df.to_csv(DATASET_CSV, index=False)

    X = df[FEATURE_COLUMNS].values.astype(np.float32)
    y = df["target_delta_t_c"].values.astype(np.float32)
    groups = df["city_id"].values
    X_train, X_val, y_train, y_val = train_test_split(X, y, test_size=0.20, random_state=42)

    factories = {
        "Ridge Regression (Baseline)": lambda: Pipeline([("scaler", StandardScaler()), ("model", Ridge(alpha=1.0))]),
        "Random Forest Regressor": lambda: RandomForestRegressor(n_estimators=100, max_depth=16, min_samples_leaf=2, n_jobs=-1, random_state=42),
        "HistGradientBoosting": lambda: HistGradientBoostingRegressor(max_iter=260, learning_rate=0.06, max_depth=8, l2_regularization=0.1, random_state=42),
    }

    results: List[Dict] = []
    fitted: Dict[str, object] = {}
    for name, fn in factories.items():
        est = fn()
        t0 = time.perf_counter()
        est.fit(X_train, y_train)
        train_s = time.perf_counter() - t0
        t1 = time.perf_counter()
        preds = est.predict(X_val)
        infer_ms = (time.perf_counter() - t1) * 1000.0
        loco = _evaluate_loco(fn, X, y, groups)
        results.append(
            {
                "name": name,
                "family": "Linear" if "Ridge" in name else "Tree Ensemble",
                "mae_c": round(float(mean_absolute_error(y_val, preds)), 4),
                "rmse_c": round(float(math.sqrt(mean_squared_error(y_val, preds))), 4),
                "r2": round(float(r2_score(y_val, preds)), 4),
                "train_seconds": round(train_s, 3),
                "val_inference_ms": round(infer_ms, 2),
                **loco,
            }
        )
        fitted[name] = est

    mlp_metrics = _train_pytorch_mlp(X_train, y_train, X_val, y_val, seed=42)
    results.append({"name": "PyTorch MLP Regressor", "family": "Neural Network", **mlp_metrics})

    best_sklearn = min((r for r in results if r["name"] in fitted), key=lambda r: r["rmse_c"])
    best_name = str(best_sklearn["name"])
    best_model = fitted[best_name]
    joblib.dump(best_model, ARTIFACTS_DIR / "best_model.joblib")

    perm = permutation_importance(best_model, X_val, y_val, n_repeats=5, random_state=42, scoring="neg_mean_absolute_error")
    imp_raw = np.maximum(0.0, perm.importances_mean)
    tot = float(imp_raw.sum()) or 1.0
    feat_imp = [
        {"feature": col, "importance_pct": round(float(v / tot * 100.0), 2), "mae_impact_c": round(float(r), 4)}
        for col, v, r in zip(FEATURE_COLUMNS, imp_raw, perm.importances_mean)
    ]
    feat_imp.sort(key=lambda item: item["importance_pct"], reverse=True)

    # ===== SUITE B: Real Observed Summer Landsat-9 LST Benchmark (ZERO PROXY!) =====
    lst_df = build_real_satellite_lst_df(cities)
    lst_df.to_csv(LST_DATASET_CSV, index=False)
    print(f"Real summer Landsat-9 dataset: {len(lst_df)} observed cells across {lst_df['city_id'].nunique()} cities", flush=True)

    lst_results: List[Dict] = []
    lst_fi: List[Dict] = []
    per_city_corr: List[Dict] = []

    if len(lst_df) >= 500:
        Xl = lst_df[LST_FEATURES].values.astype(np.float32)
        yl = lst_df["observed_lst_c"].values.astype(np.float32)
        gl = lst_df["city_id"].values
        Xl_tr, Xl_va, yl_tr, yl_va = train_test_split(Xl, yl, test_size=0.20, random_state=42)

        lst_factories = {
            "Ridge (Real LST)": lambda: Pipeline([("scaler", StandardScaler()), ("model", Ridge(alpha=2.0))]),
            "Random Forest (Real LST)": lambda: RandomForestRegressor(n_estimators=160, max_depth=14, min_samples_leaf=3, n_jobs=-1, random_state=42),
            "HistGradientBoosting (Real LST)": lambda: HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05, max_depth=6, l2_regularization=1.0, random_state=42),
        }
        best_lst_est = None
        best_lst_rmse = 999.0
        for name, fn in lst_factories.items():
            est = fn()
            est.fit(Xl_tr, yl_tr)
            preds = est.predict(Xl_va)
            rmse = float(math.sqrt(mean_squared_error(yl_va, preds)))
            mae = float(mean_absolute_error(yl_va, preds))
            r2 = float(r2_score(yl_va, preds))
            pr = _pearson(yl_va, preds)
            loco = _evaluate_loco(fn, Xl, yl, gl)
            lst_results.append(
                {
                    "name": name,
                    "mae_c": round(mae, 3),
                    "rmse_c": round(rmse, 3),
                    "r2": round(r2, 3),
                    "pearson_r": round(pr, 3),
                    **loco,
                }
            )
            if rmse < best_lst_rmse:
                best_lst_rmse = rmse
                best_lst_est = est

        if best_lst_est is not None:
            joblib.dump(best_lst_est, ARTIFACTS_DIR / "best_lst_model.joblib")
            lperm = permutation_importance(best_lst_est, Xl_va, yl_va, n_repeats=6, random_state=42, scoring="neg_mean_absolute_error")
            lraw = np.maximum(0.0, lperm.importances_mean)
            ltot = float(lraw.sum()) or 1.0
            lst_fi = sorted(
                [{"feature": col, "importance_pct": round(float(v / ltot * 100.0), 1)} for col, v in zip(LST_FEATURES, lraw)],
                key=lambda x: x["importance_pct"],
                reverse=True,
            )

        # Within-city real correlation: Sentinel-2 10m NDVI vs observed summer Landsat-9 LST
        for entry in cities:
            sub = lst_df[lst_df["city_id"] == entry["city_id"]]
            if len(sub) >= 20:
                r_ndvi_lst = _pearson(sub["s2_ndvi"].values, sub["observed_lst_c"].values)
                r_green_ndvi = _pearson(sub["green_cover"].values, sub["s2_ndvi"].values)
                per_city_corr.append(
                    {
                        "city_id": entry["city_id"],
                        "name": entry["short_name"],
                        "cells": int(len(sub)),
                        "lst_min_c": round(float(sub["observed_lst_c"].min()), 1),
                        "lst_max_c": round(float(sub["observed_lst_c"].max()), 1),
                        "r_s2_ndvi_vs_lst": round(r_ndvi_lst, 3),
                        "r_osm_green_vs_s2_ndvi": round(r_green_ndvi, 3),
                    }
                )

    payload = {
        "best_model_name": best_name,
        "dataset_rows": int(len(df)),
        "train_rows": int(len(X_train)),
        "val_rows": int(len(X_val)),
        "cities_trained": len(cities),
        "grid_cells_used": int(sum(len(c["grid"]["cells"]) for c in cities)),
        "features": FEATURE_COLUMNS,
        "provenance": {
            "real_inputs": [
                "OpenStreetMap Overpass API: buildings, roads, parks, green cover, water bodies across 7 Indian cities",
                "Open-Meteo Elevation API: 90m DEM terrain elevation across all 2,800 cells",
                "Open-Meteo Forecast & Archive API: live hourly meteorology + real historical summer peaks",
                "Sentinel-2 (COPERNICUS/S2_SR_HARMONIZED): real 10m observed NDVI across all 2,800 cells",
                "Landsat-9 (LANDSAT/LC09/C02/T1_L2): real April-June summer 30m LST across 7 Indian cities",
            ],
            "target_label_note": (
                "EcoPulse reports TWO separate benchmarks: (1) hourly 2m air-temp UHI models trained across all "
                "7 cities (19,110 rows) using a physics-calibrated proxy with Leave-One-City-Out CV, and "
                "(2) direct real-target ML models trained purely on observed April-June Landsat-9 30m LST "
                "pixels with zero proxy equations, using real 10m Sentinel-2 NDVI and OSM morphology."
            ),
        },
        "models": results,
        "feature_importance": feat_imp,
        "satellite_lst_benchmark": {
            "rows": int(len(lst_df)),
            "cities": int(lst_df["city_id"].nunique()) if len(lst_df) else 0,
            "features": LST_FEATURES,
            "models": lst_results,
            "feature_importance": lst_fi,
            "per_city_signal": per_city_corr,
        },
    }

    (ARTIFACTS_DIR / "model_metrics.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    summary = train_and_benchmark()
    print(f"\n=== AIR-TEMP MULTI-CITY ({summary['dataset_rows']} rows, {summary['cities_trained']} cities) ===")
    for m in summary["models"]:
        print(f"  {m['name']:30s} RMSE={m['rmse_c']:.4f} R2={m['r2']:.4f} LOCO_R2={m.get('loco_r2', '-')}")
    sat = summary["satellite_lst_benchmark"]
    print(f"\n=== REAL SUMMER LANDSAT-9 LST ({sat['rows']} observed cells, ZERO proxy) ===")
    for m in sat["models"]:
        print(f"  {m['name']:32s} RMSE={m['rmse_c']:.3f}C R2={m['r2']:.3f} r={m['pearson_r']:+.3f} | LOCO_RMSE={m['loco_rmse_c']:.3f}C r={m['loco_pearson_r']:+.3f}")
    print("\n=== REAL SENTINEL-2 10m NDVI vs SUMMER LANDSAT-9 LST ===")
    for c in sat["per_city_signal"]:
        print(f"  {c['name']:18s} n={c['cells']:3d} LST=[{c['lst_min_c']},{c['lst_max_c']}]C r(S2_NDVI,LST)={c['r_s2_ndvi_vs_lst']:+.3f} r(OSM_green,S2_NDVI)={c['r_osm_green_vs_s2_ndvi']:+.3f}")
