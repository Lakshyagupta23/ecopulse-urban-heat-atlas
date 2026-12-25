"""FastAPI backend serving EcoPulse Connaught Place UHI nowcasts & optimization."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Literal, Optional

import joblib
import numpy as np
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from data_pipeline import GRID_CACHE, WEATHER_CACHE, fetch_weather
from landmarks import HOW_TO_DEPLOY, describe_cell
from optimizer import INTERVENTION_CATALOG, apply_interventions_to_temps, optimize_cooling_plan
from physics_model import (
    FEATURE_COLUMNS,
    build_feature_row,
    compute_heat_index_c,
    compute_heat_risk_score,
    intervention_cooling_c,
    risk_category,
)

ROOT_DIR = Path(__file__).resolve().parent.parent
ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
METRICS_PATH = ARTIFACTS_DIR / "model_metrics.json"
MODEL_PATH = ARTIFACTS_DIR / "best_model.joblib"

app = FastAPI(
    title="EcoPulse API",
    description="Hyperlocal Urban Heat-Island Nowcaster & Cooling Optimizer for Connaught Place, Delhi",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _load_grid() -> Dict:
    if not GRID_CACHE.exists():
        raise HTTPException(status_code=503, detail="Grid cache missing. Run data_pipeline.py.")
    return json.loads(GRID_CACHE.read_text(encoding="utf-8"))


def _load_weather() -> Dict:
    if WEATHER_CACHE.exists():
        return json.loads(WEATHER_CACHE.read_text(encoding="utf-8"))
    return fetch_weather(force=False)


def _load_metrics() -> Dict:
    if not METRICS_PATH.exists():
        raise HTTPException(status_code=503, detail="Model metrics missing. Run train_models.py.")
    return json.loads(METRICS_PATH.read_text(encoding="utf-8"))


_MODEL_OBJ = None


def _get_model():
    global _MODEL_OBJ
    if _MODEL_OBJ is None:
        if not MODEL_PATH.exists():
            raise HTTPException(status_code=503, detail="Model artifact missing. Run train_models.py.")
        _MODEL_OBJ = joblib.load(MODEL_PATH)
    return _MODEL_OBJ


def _predict_base_deltas(cells: List[Dict], wx: Dict) -> Dict[str, float]:
    model = _get_model()
    rows = [
        [
            build_feature_row(
                cell=c,
                temp_c=float(wx["temp_c"]),
                rh_pct=float(wx["rh_pct"]),
                wind_kmh=float(wx["wind_kmh"]),
                solar_wm2=float(wx["solar_wm2"]),
                hour_local=float(wx["hour_local"]),
                prev_solar_wm2=float(wx["prev_solar_wm2"]),
            )[col]
            for col in FEATURE_COLUMNS
        ]
        for c in cells
    ]
    preds = model.predict(np.array(rows, dtype=np.float32))
    return {str(c["id"]): round(float(p), 3) for c, p in zip(cells, preds)}


class OptimizeRequest(BaseModel):
    scenario: Literal["live", "plus3h", "summer"] = "summer"
    budget_inr: int = Field(default=500000, ge=12000, le=5000000)
    existing_placements: Dict[str, Literal["tree", "cool_roof", "pocket_park"]] = Field(default_factory=dict)
    allowed_types: Optional[List[Literal["tree", "cool_roof", "pocket_park"]]] = None
    balanced_mix: bool = False


class PredictRequest(BaseModel):
    scenario: Literal["live", "plus3h", "summer"] = "live"
    placements: Dict[str, Literal["tree", "cool_roof", "pocket_park"]] = Field(default_factory=dict)


@app.get("/api/health")
def health() -> Dict:
    return {
        "status": "ok",
        "grid_cached": GRID_CACHE.exists(),
        "weather_cached": WEATHER_CACHE.exists(),
        "model_ready": MODEL_PATH.exists(),
    }


@app.get("/api/weather")
def weather(refresh: bool = Query(default=False)) -> Dict:
    return fetch_weather(force=refresh) if refresh else _load_weather()


@app.get("/api/models")
def models() -> Dict:
    return _load_metrics()


@app.get("/api/interventions")
def interventions() -> Dict:
    return {"catalog": INTERVENTION_CATALOG}


@app.get("/api/grid")
def grid_state(scenario: Literal["live", "plus3h", "summer"] = Query(default="live")) -> Dict:
    grid = _load_grid()
    wx_payload = _load_weather()
    wx = wx_payload["scenarios"][scenario]
    cells = grid["cells"]
    base_deltas = _predict_base_deltas(cells, wx)
    ambient = float(wx["temp_c"])

    enriched_cells = []
    high_risk = 0
    extreme = 0
    temps = []
    deltas = []

    for c in cells:
        cid = str(c["id"])
        dt = base_deltas[cid]
        pred_t = round(ambient + dt, 2)
        hi = compute_heat_index_c(pred_t, float(wx["rh_pct"]))
        risk_lvl = risk_category(ambient, dt)
        risk_score = compute_heat_risk_score(dt, float(c["exposure_weight"]), ambient)
        if risk_lvl == "High":
            high_risk += 1
        elif risk_lvl == "Extreme":
            high_risk += 1
            extreme += 1
        temps.append(pred_t)
        deltas.append(dt)

        enriched_cells.append(
            {
                **c,
                **describe_cell(c),
                "delta_t_c": dt,
                "predicted_temp_c": pred_t,
                "heat_index_c": hi,
                "risk_score": risk_score,
                "risk_level": risk_lvl,
                "cooling_potential": {
                    "tree": intervention_cooling_c(c, "tree"),
                    "cool_roof": intervention_cooling_c(c, "cool_roof"),
                    "pocket_park": intervention_cooling_c(c, "pocket_park"),
                },
            }
        )

    return {
        "zone": grid["zone"],
        "center": grid["center"],
        "bbox": grid["bbox"],
        "rows": grid["rows"],
        "cols": grid["cols"],
        "cell_size_m": grid["cell_size_m"],
        "sources": grid["sources"],
        "weather_mode": wx_payload.get("mode", "cached"),
        "weather_source": wx_payload.get("source", "Open-Meteo"),
        "scenario": scenario,
        "weather": wx,
        "summary": {
            "ambient_temp_c": round(ambient, 2),
            "peak_temp_c": round(max(temps), 2),
            "min_temp_c": round(min(temps), 2),
            "mean_temp_c": round(sum(temps) / len(temps), 2),
            "max_delta_t_c": round(max(deltas), 2),
            "mean_delta_t_c": round(sum(deltas) / len(deltas), 2),
            "high_risk_cells": high_risk,
            "extreme_cells": extreme,
        },
        "interventions": INTERVENTION_CATALOG,
        "how_to_deploy": HOW_TO_DEPLOY,
        "cells": enriched_cells,
    }


@app.post("/api/predict")
def predict_custom(req: PredictRequest) -> Dict:
    grid = _load_grid()
    wx_payload = _load_weather()
    wx = wx_payload["scenarios"][req.scenario]
    cells = grid["cells"]
    base_deltas = _predict_base_deltas(cells, wx)
    ambient = float(wx["temp_c"])

    updated = apply_interventions_to_temps(cells, base_deltas, req.placements, ambient)
    spent = sum(
        int(INTERVENTION_CATALOG[kind]["cost_inr"])
        for kind in req.placements.values()
        if kind in INTERVENTION_CATALOG
    )

    base_temps = [ambient + base_deltas[str(c["id"])] for c in cells]
    new_temps = [float(updated[str(c["id"])]["predicted_temp_c"]) for c in cells]
    base_hr = sum(1 for c in cells if risk_category(ambient, base_deltas[str(c["id"])]) in ("High", "Extreme"))
    new_hr = sum(1 for c in cells if updated[str(c["id"])]["risk_level"] in ("High", "Extreme"))

    return {
        "scenario": req.scenario,
        "spent_inr": spent,
        "placement_count": len(req.placements),
        "impact": {
            "peak_temp_drop_c": round(max(base_temps) - max(new_temps), 2),
            "mean_temp_drop_c": round(sum(base_temps) / len(base_temps) - sum(new_temps) / len(new_temps), 2),
            "high_risk_cells_reduced": base_hr - new_hr,
        },
        "cells_after": updated,
    }


@app.post("/api/optimize")
def optimize(req: OptimizeRequest) -> Dict:
    grid = _load_grid()
    wx_payload = _load_weather()
    wx = wx_payload["scenarios"][req.scenario]
    cells = grid["cells"]
    base_deltas = _predict_base_deltas(cells, wx)
    ambient = float(wx["temp_c"])

    return optimize_cooling_plan(
        cells=cells,
        base_deltas=base_deltas,
        budget_inr=req.budget_inr,
        ambient_temp_c=ambient,
        existing_placements=req.existing_placements,
        allowed_types=req.allowed_types,
        balanced_mix=req.balanced_mix,
    )
