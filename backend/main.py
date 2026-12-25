"""FastAPI backend serving EcoPulse UHI nowcasts, routing, ROI & optimization."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, List, Literal, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from city_presets import CITY_PRESETS, get_city_landmarks, get_city_spec, list_city_summaries
from data_pipeline import (
    DATA_DIR,
    GRID_CACHE,
    WEATHER_CACHE,
    build_city_grid_and_weather,
    build_custom_online_city,
    fetch_weather,
    geocode_place,
)
from flood import compute_combined_hazard, compute_flood_scores
from interventions import (
    HOW_TO_DEPLOY_BY_KIND,
    INTERVENTION_CATALOG,
    build_mode_payload,
    compute_intervention_impacts,
)
from landmarks import describe_cell
from optimizer import apply_interventions_to_temps, optimize_cooling_plan
from pareto import generate_pareto_frontier
from physics_model import (
    BASE_ELEVATION_M,
    FEATURE_COLUMNS,
    build_feature_row,
    compute_heat_index_c,
    compute_heat_risk_score,
    intervention_cooling_c,
    risk_category,
)
from roi import compute_5yr_roi, compute_heat_health_advisory
from routing import compute_cool_walk
from satellite_calibration import (
    GEE_EXPORT_SCRIPT,
    calibrate_from_csv,
    fetch_live_landsat9_calibration,
    get_gee_status,
)
from sensors import clear_readings, ingest_reading, seed_demo_sensors, validate_against_predictions
from storage import resolve_read_path
from tree_predictor import PureTreeEnsemble

ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
METRICS_PATH = ARTIFACTS_DIR / "model_metrics.json"
MODEL_TREES_PATH = ARTIFACTS_DIR / "best_model_trees.json"
MODEL_PATH = ARTIFACTS_DIR / "best_model.joblib"

app = FastAPI(
    title="EcoPulse API",
    description="Hyperlocal Urban Heat-Island Nowcaster, Cool-Walk Router & Cooling Optimizer",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _city_paths(city: str) -> tuple[Path, Path]:
    spec = get_city_spec(city)
    if spec is None:
        raise HTTPException(status_code=404, detail=f"Unknown city preset: {city}")
    return resolve_read_path(str(spec["grid_file"])), resolve_read_path(str(spec["weather_file"]))


def _load_grid(city: str = "cp_delhi") -> Dict:
    grid_path, _ = _city_paths(city)
    if not grid_path.exists():
        raise HTTPException(status_code=404, detail=f"City '{city}' is not cached yet. Call POST /api/city/load first.")
    return json.loads(grid_path.read_text(encoding="utf-8"))


def _load_weather(city: str = "cp_delhi") -> Dict:
    _, wx_path = _city_paths(city)
    if wx_path.exists():
        return json.loads(wx_path.read_text(encoding="utf-8"))
    if city == "cp_delhi":
        return fetch_weather(force=False)
    raise HTTPException(status_code=404, detail=f"Weather for '{city}' is not cached yet.")


def _load_metrics() -> Dict:
    if not METRICS_PATH.exists():
        raise HTTPException(status_code=503, detail="Model metrics missing. Run train_models.py.")
    return json.loads(METRICS_PATH.read_text(encoding="utf-8"))


_MODEL_OBJ = None


def _get_model():
    global _MODEL_OBJ
    if _MODEL_OBJ is None:
        if MODEL_TREES_PATH.exists():
            _MODEL_OBJ = PureTreeEnsemble.from_json(MODEL_TREES_PATH)
        elif MODEL_PATH.exists():
            import joblib
            _MODEL_OBJ = joblib.load(MODEL_PATH)
        else:
            raise HTTPException(status_code=503, detail="Model artifact missing. Run train_models.py.")
    return _MODEL_OBJ


def _hourly_scenario_weather(wx_payload: Dict, scenario: str, hour: Optional[int]) -> Dict:
    wx = dict(wx_payload["scenarios"][scenario])
    if hour is None:
        return wx
    h = max(0, min(23, int(hour)))
    # Use real Open-Meteo hourly entries when available for live/plus3h
    if scenario in ("live", "plus3h"):
        for item in wx_payload.get("hourly_preview", []):
            if str(item["time"])[11:13] == f"{h:02d}":
                prev_h = (h - 1) % 24
                prev_solar = 0.0
                for p in wx_payload.get("hourly_preview", []):
                    if str(p["time"])[11:13] == f"{prev_h:02d}":
                        prev_solar = float(p["solar_wm2"])
                        break
                return {
                    **wx,
                    "time_label": f"Time-Lapse {h:02d}:00 IST",
                    "temp_c": float(item["temp_c"]),
                    "rh_pct": float(item["rh_pct"]),
                    "wind_kmh": float(item["wind_kmh"]),
                    "solar_wm2": float(item["solar_wm2"]),
                    "prev_solar_wm2": prev_solar,
                    "hour_local": float(h),
                }
    # Diurnal Delhi summer stress curve for 00:00..23:00 playback
    t_peak = float(wx_payload["scenarios"]["summer"]["temp_c"])
    t_min = t_peak - 14.0
    wave = 0.5 - 0.5 * math.cos(((h - 4.0) / 24.0) * 2.0 * math.pi)
    temp_c = t_min + (t_peak - t_min) * wave
    solar = max(0.0, 920.0 * math.sin(((h - 6.0) / 12.0) * math.pi)) if 6 <= h <= 18 else 0.0
    ph = (h - 1) % 24
    prev_solar = max(0.0, 920.0 * math.sin(((ph - 6.0) / 12.0) * math.pi)) if 6 <= ph <= 18 else 0.0
    rh = max(20.0, min(68.0, float(wx["rh_pct"]) + 24.0 * (1.0 - wave)))
    wind = max(3.0, 5.2 + 2.8 * math.sin(((h - 8.0) / 24.0) * 2.0 * math.pi))
    return {
        **wx,
        "time_label": f"Summer Time-Lapse {h:02d}:00 IST",
        "temp_c": round(temp_c, 2),
        "rh_pct": round(rh, 1),
        "wind_kmh": round(wind, 1),
        "solar_wm2": round(solar, 1),
        "prev_solar_wm2": round(prev_solar, 1),
        "hour_local": float(h),
    }


def _predict_base_deltas(cells: List[Dict], wx: Dict) -> Dict[str, float]:
    """Predict UHI delta_t_c using within-city relative elevation around Delhi baseline.

    Prevents out-of-distribution altitude shifts (e.g., Bengaluru at ~918 m) from
    double-counting the lapse rate already present in Open-Meteo ambient temp_c.
    """
    model = _get_model()
    mean_elev = sum(float(c["elevation_m"]) for c in cells) / max(1, len(cells))
    rows = []
    for c in cells:
        shifted_cell = {
            **c,
            "elevation_m": BASE_ELEVATION_M + (float(c["elevation_m"]) - mean_elev),
        }
        feat = build_feature_row(
            cell=shifted_cell,
            temp_c=float(wx["temp_c"]),
            rh_pct=float(wx["rh_pct"]),
            wind_kmh=float(wx["wind_kmh"]),
            solar_wm2=float(wx["solar_wm2"]),
            hour_local=float(wx["hour_local"]),
            prev_solar_wm2=float(wx["prev_solar_wm2"]),
        )
        rows.append([float(feat[col]) for col in FEATURE_COLUMNS])
    preds = model.predict(rows)
    return {str(c["id"]): round(float(p), 3) for c, p in zip(cells, preds)}


class CityLoadRequest(BaseModel):
    city_id: str


class CustomCityLoadRequest(BaseModel):
    name: str
    lat: float = Field(ge=-80.0, le=80.0)
    lon: float = Field(ge=-180.0, le=180.0)


class OptimizeRequest(BaseModel):
    city: str = "cp_delhi"
    scenario: Literal["live", "plus3h", "summer"] = "summer"
    mode: Literal["temp", "flood", "combined", "health", "ndvi"] = "temp"
    hour: Optional[int] = Field(default=None, ge=0, le=23)
    rainfall_mm_hr: float = Field(default=50.0, ge=10.0, le=200.0)
    budget_inr: int = Field(default=480000, ge=9000, le=5000000)
    existing_placements: Dict[str, str] = Field(default_factory=dict)
    allowed_types: Optional[List[str]] = None
    balanced_mix: bool = False
    cost_overrides: Optional[Dict[str, int]] = None


class PredictRequest(BaseModel):
    city: str = "cp_delhi"
    scenario: Literal["live", "plus3h", "summer"] = "live"
    hour: Optional[int] = Field(default=None, ge=0, le=23)
    rainfall_mm_hr: float = Field(default=50.0, ge=10.0, le=200.0)
    placements: Dict[str, str] = Field(default_factory=dict)
    cost_overrides: Optional[Dict[str, int]] = None


class RouteRequest(BaseModel):
    city: str = "cp_delhi"
    scenario: Literal["live", "plus3h", "summer"] = "summer"
    hour: Optional[int] = Field(default=None, ge=0, le=23)
    start_id: str
    end_id: str
    placements: Dict[str, str] = Field(default_factory=dict)


def _cost_dict(overrides: Optional[Dict[str, int]]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    if overrides:
        for k, v in overrides.items():
            if k in INTERVENTION_CATALOG and v is not None:
                floor = int(INTERVENTION_CATALOG[k].get("min_cost_inr", 5000))
                out[k] = max(floor, min(500000, int(v)))
    return out


def _validate_placements(placements: Dict[str, str]) -> Dict[str, str]:
    invalid = sorted({k for k in placements.values() if k not in INTERVENTION_CATALOG})
    if invalid:
        raise HTTPException(status_code=400, detail=f"Unknown intervention types: {', '.join(invalid)}")
    return placements


def _attach_flood_and_ndvi(
    cells: List[Dict],
    base_deltas: Dict[str, float],
    ambient: float,
    rh_pct: float,
    rainfall_mm_hr: float = 50.0,
) -> List[Dict]:
    flood_map = compute_flood_scores(cells, rainfall_mm_hr=rainfall_mm_hr)
    out: List[Dict] = []
    for c in cells:
        cid = str(c["id"])
        dt = base_deltas[cid]
        pred_t = round(ambient + dt, 2)
        hi = compute_heat_index_c(pred_t, rh_pct)
        if c.get("s2_ndvi") is not None:
            ndvi_val = round(float(c["s2_ndvi"]), 3)
        else:
            ndvi_val = round(max(-0.15, min(0.85, 0.78 * float(c["green_cover"]) - 0.14 * float(c["road_impervious"]) + 0.05)), 3)
        out.append({**c, **flood_map[cid], "heat_index_c": hi, "ndvi_proxy": ndvi_val})
    return out


@app.get("/api/health")
def health() -> Dict:
    return {
        "status": "ok",
        "grid_cached": resolve_read_path(GRID_CACHE.name).exists(),
        "weather_cached": resolve_read_path(WEATHER_CACHE.name).exists(),
        "model_ready": MODEL_TREES_PATH.exists() or MODEL_PATH.exists(),
    }


@app.get("/api/cities")
def cities() -> Dict:
    return {"cities": list_city_summaries()}


@app.get("/api/geocode")
def geocode(q: str = Query(min_length=2, max_length=120)) -> Dict:
    try:
        return {"results": geocode_place(q, limit=5)}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Online geocoding failed: {exc}")


@app.post("/api/city/load_custom")
def load_custom_city(req: CustomCityLoadRequest) -> Dict:
    try:
        cid, grid, _ = build_custom_online_city(req.name, req.lat, req.lon)
        return {
            "status": "ready",
            "city_id": cid,
            "name": grid["zone"],
            "cells": len(grid["cells"]),
            "source": grid["sources"]["osm_mirror"],
            "counts": grid["sources"]["counts"],
            "landmarks_count": len(grid.get("landmarks") or []),
            "data_quality": grid.get("data_quality"),
        }
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Could not build custom city grid: {exc}")


@app.post("/api/city/load")
def load_city(req: CityLoadRequest) -> Dict:
    if get_city_spec(req.city_id) is None:
        raise HTTPException(status_code=404, detail=f"Unknown city preset: {req.city_id}")
    try:
        grid, _ = build_city_grid_and_weather(req.city_id)
        return {
            "status": "ready",
            "city_id": req.city_id,
            "name": grid["zone"],
            "cells": len(grid["cells"]),
            "source": grid["sources"]["osm_mirror"],
            "counts": grid["sources"]["counts"],
        }
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Could not fetch live data for {req.city_id}: {exc}.",
        )


@app.get("/api/weather")
def weather(city: str = Query(default="cp_delhi"), refresh: bool = Query(default=False)) -> Dict:
    return fetch_weather(force=refresh) if (refresh and city == "cp_delhi") else _load_weather(city)


@app.get("/api/models")
def models() -> Dict:
    return _load_metrics()


@app.get("/api/interventions")
def interventions() -> Dict:
    return build_mode_payload()


@app.get("/api/grid")
def grid_state(
    scenario: Literal["live", "plus3h", "summer"] = Query(default="live"),
    city: str = Query(default="cp_delhi"),
    hour: Optional[int] = Query(default=None, ge=0, le=23),
    rainfall_mm_hr: float = Query(default=50.0, ge=10.0, le=200.0),
) -> Dict:
    grid = _load_grid(city)
    wx_payload = _load_weather(city)
    wx = _hourly_scenario_weather(wx_payload, scenario, hour)
    cells = grid["cells"]
    base_deltas = _predict_base_deltas(cells, wx)
    flood_map = compute_flood_scores(cells, rainfall_mm_hr=rainfall_mm_hr)
    ambient = float(wx["temp_c"])

    enriched_cells = []
    high_risk = 0
    extreme = 0
    flood_high = 0
    temps = []
    deltas = []
    his = []

    raw_lms = grid.get("landmarks") if city.startswith("custom_") and grid.get("landmarks") else get_city_landmarks(city)
    lm_tuples = [(str(lm[0]), float(lm[1]), float(lm[2])) for lm in raw_lms]
    bbox = grid["bbox"]
    visible_lms = [
        {
            "label": name.split("(")[0].split(" / ")[0].strip(),
            "full_name": name,
            "lat": float(lat),
            "lon": float(lon),
        }
        for name, lat, lon in lm_tuples
        if bbox["south"] <= lat <= bbox["north"] and bbox["west"] <= lon <= bbox["east"]
    ][:8]

    for c in cells:
        cid = str(c["id"])
        dt = base_deltas[cid]
        pred_t = round(ambient + dt, 2)
        hi = compute_heat_index_c(pred_t, float(wx["rh_pct"]))
        risk_lvl = risk_category(ambient, dt)
        risk_score = compute_heat_risk_score(dt, float(c["exposure_weight"]), ambient)
        flood_info = flood_map[cid]
        combined_info = compute_combined_hazard(risk_score, float(flood_info["flood_risk_score"]))
        if c.get("s2_ndvi") is not None:
            ndvi_proxy = round(float(c["s2_ndvi"]), 3)
        else:
            ndvi_proxy = round(max(-0.15, min(0.85, 0.78 * float(c["green_cover"]) - 0.14 * float(c["road_impervious"]) + 0.05)), 3)
        if risk_lvl == "High":
            high_risk += 1
        elif risk_lvl == "Extreme":
            high_risk += 1
            extreme += 1
        if str(flood_info["flood_risk_level"]) in ("High", "Severe"):
            flood_high += 1
        temps.append(pred_t)
        deltas.append(dt)
        his.append(hi)

        enriched_cells.append(
            {
                **c,
                **describe_cell(c, city, override_landmarks=lm_tuples if city.startswith("custom_") else None),
                **flood_info,
                **combined_info,
                "delta_t_c": dt,
                "predicted_temp_c": pred_t,
                "heat_index_c": hi,
                "ndvi_proxy": ndvi_proxy,
                "risk_score": risk_score,
                "risk_level": risk_lvl,
                "cooling_potential": {
                    "tree": intervention_cooling_c(c, "tree"),
                    "cool_roof": intervention_cooling_c(c, "cool_roof"),
                    "pocket_park": intervention_cooling_c(c, "pocket_park"),
                },
                "intervention_impacts": {
                    kind: compute_intervention_impacts({**c, **flood_info}, kind)
                    for kind in INTERVENTION_CATALOG
                },
            }
        )

    peak_t = max(temps)
    peak_hi = max(his)
    advisory = compute_heat_health_advisory(peak_t, peak_hi)

    return {
        "city_id": city,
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
        "hour": hour,
        "rainfall_mm_hr": rainfall_mm_hr,
        "ndvi_source": "Sentinel-2 10m (observed)" if any(c.get("s2_ndvi") is not None for c in cells) else "OSM morphology proxy",
        "weather": wx,
        "hourly_preview": wx_payload.get("hourly_preview", [])[:24],
        "advisory": advisory,
        "summary": {
            "ambient_temp_c": round(ambient, 2),
            "peak_temp_c": round(peak_t, 2),
            "peak_heat_index_c": round(peak_hi, 2),
            "min_temp_c": round(min(temps), 2),
            "mean_temp_c": round(sum(temps) / len(temps), 2),
            "max_delta_t_c": round(max(deltas), 2),
            "mean_delta_t_c": round(sum(deltas) / len(deltas), 2),
            "high_risk_cells": high_risk,
            "extreme_cells": extreme,
            "flood_risk_cells": flood_high,
        },
        "satellite_note": (
            "Aerial tiles via free Esri World Imagery; NDVI overlay is derived from real OSM green/impervious morphology. "
            "Landsat-9 median LST caches calibrate spatial bias via Research Lab."
        ),
        "interventions": INTERVENTION_CATALOG,
        "modes": build_mode_payload()["modes"],
        "mode_order": build_mode_payload()["mode_order"],
        "how_to_deploy": HOW_TO_DEPLOY_BY_KIND,
        "data_quality": grid.get("data_quality") or {
            "osm_real": int(grid["sources"]["counts"]["buildings"]) > 0 or int(grid["sources"]["counts"]["roads"]) > 0,
            "elevation_real": "90m DEM" in str(grid["sources"]["elevation"]),
            "landmarks_source": "osm_overpass" if city.startswith("custom_") else "preset_verified",
        },
        "summer_peak_source": wx_payload.get("summer_peak_source", "Preset peak stress test"),
        "landmarks": visible_lms,
        "cells": enriched_cells,
    }


@app.post("/api/predict")
def predict_custom(req: PredictRequest) -> Dict:
    _validate_placements(req.placements)
    grid = _load_grid(req.city)
    wx_payload = _load_weather(req.city)
    wx = _hourly_scenario_weather(wx_payload, req.scenario, req.hour)
    raw_cells = grid["cells"]
    base_deltas = _predict_base_deltas(raw_cells, wx)
    ambient = float(wx["temp_c"])
    rh_pct = float(wx["rh_pct"])
    cells = _attach_flood_and_ndvi(raw_cells, base_deltas, ambient, rh_pct, rainfall_mm_hr=req.rainfall_mm_hr)

    cost_ov = _cost_dict(req.cost_overrides)
    updated = apply_interventions_to_temps(cells, base_deltas, req.placements, ambient, rh_pct=rh_pct)
    counts: Dict[str, int] = {}
    spent = 0
    for kind in req.placements.values():
        if kind in INTERVENTION_CATALOG:
            counts[kind] = counts.get(kind, 0) + 1
            spent += cost_ov.get(kind, int(INTERVENTION_CATALOG[kind]["cost_inr"]))

    base_temps = [ambient + base_deltas[str(c["id"])] for c in cells]
    new_temps = [float(updated[str(c["id"])]["predicted_temp_c"]) for c in cells]
    base_hr = sum(1 for c in cells if risk_category(ambient, base_deltas[str(c["id"])]) in ("High", "Extreme"))
    new_hr = sum(1 for c in cells if updated[str(c["id"])]["risk_level"] in ("High", "Extreme"))
    flood_base_high = sum(1 for c in cells if float(c["flood_risk_score"]) >= 52.0)
    flood_after_high = sum(1 for v in updated.values() if float(v["flood_risk_score"]) >= 52.0)
    n = max(1, len(cells))

    return {
        "scenario": req.scenario,
        "spent_inr": spent,
        "placement_count": len(req.placements),
        "impact": {
            "peak_temp_drop_c": round(max(base_temps) - max(new_temps), 2),
            "mean_temp_drop_c": round(sum(base_temps) / n - sum(new_temps) / n, 2),
            "high_risk_cells_reduced": base_hr - new_hr,
            "flood_risk_drop_avg": round(sum(float(v["flood_drop_pts"]) for v in updated.values()) / n, 2),
            "flood_high_reduced": flood_base_high - flood_after_high,
            "mean_hi_drop_c": round(sum(float(v["hi_drop_c"]) for v in updated.values()) / n, 2),
            "mean_ndvi_gain": round(sum(float(v["ndvi_gain"]) for v in updated.values()) / n, 3),
        },
        "roi_5yr": compute_5yr_roi(counts, spent),
        "cells_after": updated,
    }


@app.post("/api/optimize")
def optimize(req: OptimizeRequest) -> Dict:
    _validate_placements(req.existing_placements)
    grid = _load_grid(req.city)
    wx_payload = _load_weather(req.city)
    wx = _hourly_scenario_weather(wx_payload, req.scenario, req.hour)
    raw_cells = grid["cells"]
    base_deltas = _predict_base_deltas(raw_cells, wx)
    ambient = float(wx["temp_c"])
    rh_pct = float(wx["rh_pct"])
    cells = _attach_flood_and_ndvi(raw_cells, base_deltas, ambient, rh_pct, rainfall_mm_hr=req.rainfall_mm_hr)

    return optimize_cooling_plan(
        cells=cells,
        base_deltas=base_deltas,
        budget_inr=req.budget_inr,
        ambient_temp_c=ambient,
        existing_placements=req.existing_placements,
        allowed_types=req.allowed_types,
        balanced_mix=req.balanced_mix,
        cost_overrides=_cost_dict(req.cost_overrides),
        mode=req.mode,
        rh_pct=rh_pct,
    )


@app.post("/api/compare_strategies")
def compare_strategies(req: OptimizeRequest) -> Dict:
    grid = _load_grid(req.city)
    wx_payload = _load_weather(req.city)
    wx = _hourly_scenario_weather(wx_payload, req.scenario, req.hour)
    raw_cells = grid["cells"]
    base_deltas = _predict_base_deltas(raw_cells, wx)
    ambient = float(wx["temp_c"])
    rh_pct = float(wx["rh_pct"])
    cells = _attach_flood_and_ndvi(raw_cells, base_deltas, ambient, rh_pct, rainfall_mm_hr=req.rainfall_mm_hr)
    cost_ov = _cost_dict(req.cost_overrides)

    pure = optimize_cooling_plan(
        cells, base_deltas, req.budget_inr, ambient,
        balanced_mix=False, cost_overrides=cost_ov, mode=req.mode, rh_pct=rh_pct,
    )
    balanced = optimize_cooling_plan(
        cells, base_deltas, req.budget_inr, ambient,
        balanced_mix=True, cost_overrides=cost_ov, mode=req.mode, rh_pct=rh_pct,
    )
    strip = lambda res: {
        "spent_inr": res["spent_inr"],
        "counts": res["counts"],
        "impact": res["impact"],
        "roi_5yr": {
            "total_5yr_inr_saved": res["roi_5yr"]["total_5yr_inr_saved"],
            "total_5yr_co2_tonnes": res["roi_5yr"]["total_5yr_co2_tonnes"],
            "estimated_payback_years": res["roi_5yr"]["estimated_payback_years"],
        },
    }
    return {"mode": req.mode, "budget_inr": req.budget_inr, "cost_optimal": strip(pure), "balanced_mix": strip(balanced)}


@app.post("/api/route")
def route_cool_walk(req: RouteRequest) -> Dict:
    grid = _load_grid(req.city)
    wx_payload = _load_weather(req.city)
    wx = _hourly_scenario_weather(wx_payload, req.scenario, req.hour)
    cells = grid["cells"]
    base_deltas = _predict_base_deltas(cells, wx)
    ambient = float(wx["temp_c"])

    if req.placements:
        updated = apply_interventions_to_temps(cells, base_deltas, req.placements, ambient)
        temps_by_id = {cid: float(info["predicted_temp_c"]) for cid, info in updated.items()}
    else:
        temps_by_id = {str(c["id"]): round(ambient + base_deltas[str(c["id"])], 2) for c in cells}

    try:
        return compute_cool_walk(cells, temps_by_id, req.start_id, req.end_id, city_id=req.city)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class SensorIngestRequest(BaseModel):
    device_id: str = Field(min_length=2, max_length=64)
    name: str = Field(default="Street Node", max_length=80)
    city: str = "cp_delhi"
    lat: float = Field(ge=-80.0, le=80.0)
    lon: float = Field(ge=-180.0, le=180.0)
    temp_c: float = Field(ge=-20.0, le=65.0)
    rh_pct: float = Field(default=40.0, ge=0.0, le=100.0)


class CalibrateCsvRequest(BaseModel):
    city: str = "cp_delhi"
    scenario: Literal["live", "plus3h", "summer"] = "summer"
    hour: Optional[int] = Field(default=None, ge=0, le=23)
    csv_text: str = Field(min_length=12)


@app.post("/api/pareto")
def pareto_frontier(req: OptimizeRequest) -> Dict:
    grid = _load_grid(req.city)
    wx_payload = _load_weather(req.city)
    wx = _hourly_scenario_weather(wx_payload, req.scenario, req.hour)
    raw_cells = grid["cells"]
    base_deltas = _predict_base_deltas(raw_cells, wx)
    ambient = float(wx["temp_c"])
    rh_pct = float(wx["rh_pct"])
    cells = _attach_flood_and_ndvi(raw_cells, base_deltas, ambient, rh_pct, rainfall_mm_hr=req.rainfall_mm_hr)
    return generate_pareto_frontier(
        cells=cells,
        base_deltas=base_deltas,
        max_budget_inr=req.budget_inr,
        ambient_temp_c=ambient,
        cost_overrides=_cost_dict(req.cost_overrides),
        mode=req.mode,
        rh_pct=rh_pct,
    )


@app.get("/api/sensors")
def get_sensors(
    city: str = Query(default="cp_delhi"),
    scenario: Literal["live", "plus3h", "summer"] = Query(default="live"),
    hour: Optional[int] = Query(default=None, ge=0, le=23),
) -> Dict:
    grid = _load_grid(city)
    wx_payload = _load_weather(city)
    wx = _hourly_scenario_weather(wx_payload, scenario, hour)
    cells = grid["cells"]
    base_deltas = _predict_base_deltas(cells, wx)
    ambient = float(wx["temp_c"])
    preds = {str(c["id"]): round(ambient + base_deltas[str(c["id"])], 2) for c in cells}
    return validate_against_predictions(city, cells, preds)


@app.post("/api/sensors/ingest")
def post_sensor_ingest(req: SensorIngestRequest) -> Dict:
    saved = ingest_reading(req.model_dump())
    return {"status": "ok", "reading": saved}


@app.post("/api/sensors/demo")
def post_sensor_demo(
    city: str = Query(default="cp_delhi"),
    scenario: Literal["live", "plus3h", "summer"] = Query(default="live"),
) -> Dict:
    grid = _load_grid(city)
    wx_payload = _load_weather(city)
    wx = _hourly_scenario_weather(wx_payload, scenario, None)
    cells = grid["cells"]
    base_deltas = _predict_base_deltas(cells, wx)
    ambient = float(wx["temp_c"])
    preds = {str(c["id"]): round(ambient + base_deltas[str(c["id"])], 2) for c in cells}
    seeded = seed_demo_sensors(city, cells, preds)
    return {"status": "ok", "seeded": len(seeded)}


@app.delete("/api/sensors")
def delete_sensors() -> Dict:
    clear_readings()
    return {"status": "cleared"}


class GeeFetchRequest(BaseModel):
    city: str = "cp_delhi"
    scenario: Literal["live", "plus3h", "summer"] = "summer"
    hour: Optional[int] = Field(default=None, ge=0, le=23)
    project_id: Optional[str] = None
    force: bool = False


@app.get("/api/satellite/gee_script")
def get_gee_script() -> Dict:
    return {"script": GEE_EXPORT_SCRIPT}


@app.get("/api/satellite/status")
def get_satellite_status(project_id: Optional[str] = Query(default=None)) -> Dict:
    return get_gee_status(project_id)


@app.post("/api/satellite/fetch_gee")
def post_fetch_gee(req: GeeFetchRequest) -> Dict:
    grid = _load_grid(req.city)
    wx_payload = _load_weather(req.city)
    wx = _hourly_scenario_weather(wx_payload, req.scenario, req.hour)
    cells = grid["cells"]
    base_deltas = _predict_base_deltas(cells, wx)
    ambient = float(wx["temp_c"])
    preds = {str(c["id"]): round(ambient + base_deltas[str(c["id"])], 2) for c in cells}
    try:
        return fetch_live_landsat9_calibration(
            city_id=req.city,
            bbox=grid["bbox"],
            cells=cells,
            preds_by_id=preds,
            project_id=req.project_id,
            force=req.force,
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.post("/api/satellite/calibrate")
def post_calibrate_satellite(req: CalibrateCsvRequest) -> Dict:
    grid = _load_grid(req.city)
    wx_payload = _load_weather(req.city)
    wx = _hourly_scenario_weather(wx_payload, req.scenario, req.hour)
    cells = grid["cells"]
    base_deltas = _predict_base_deltas(cells, wx)
    ambient = float(wx["temp_c"])
    preds = {str(c["id"]): round(ambient + base_deltas[str(c["id"])], 2) for c in cells}
    try:
        return calibrate_from_csv(req.csv_text, cells, preds)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
