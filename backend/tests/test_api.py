"""Pytest checks for EcoPulse v2 backend API, routing, ROI, advisory, and optimizer."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from main import app  # noqa: E402

client = TestClient(app)


def test_health_ready():
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["grid_cached"] is True
    assert body["model_ready"] is True


def test_cities_listed():
    res = client.get("/api/cities")
    assert res.status_code == 200
    cities = res.json()["cities"]
    ids = [c["id"] for c in cities]
    assert "cp_delhi" in ids
    assert "ghaziabad_ipec" in ids
    assert "hauz_khas" in ids
    assert "bengaluru_mg" in ids


def test_grid_returns_400_cp_cells_and_advisory():
    for scenario in ("live", "plus3h", "summer"):
        res = client.get(f"/api/grid?scenario={scenario}")
        assert res.status_code == 200
        body = res.json()
        assert len(body["cells"]) == 400
        assert body["summary"]["peak_temp_c"] >= body["summary"]["mean_temp_c"]
        assert "tier" in body["advisory"]
        assert "ndvi_proxy" in body["cells"][0]
        assert "zone_name" in body["cells"][0]


def test_grid_hourly_timelapse():
    night = client.get("/api/grid?scenario=summer&hour=3").json()
    peak = client.get("/api/grid?scenario=summer&hour=14").json()
    assert peak["summary"]["peak_temp_c"] > night["summary"]["peak_temp_c"] + 5.0


def test_models_metrics_loaded():
    res = client.get("/api/models")
    assert res.status_code == 200
    body = res.json()
    assert len(body["models"]) == 4
    assert body["best_model_name"]
    assert len(body["feature_importance"]) > 5


def test_optimizer_respects_budget_cost_overrides_and_roi():
    budget = 350000
    res = client.post(
        "/api/optimize",
        json={
            "scenario": "summer",
            "budget_inr": budget,
            "balanced_mix": True,
            "cost_overrides": {"tree": 10000, "cool_roof": 16000, "pocket_park": 30000},
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["spent_inr"] <= budget
    assert len(body["actions"]) > 0
    assert body["impact"]["mean_temp_drop_c"] > 0
    assert body["impact"]["exposure_reduction_pct"] > 0
    assert body["roi_5yr"]["total_5yr_inr_saved"] > 0
    assert len(body["roi_5yr"]["yearly"]) == 5


def test_compare_strategies():
    res = client.post("/api/compare_strategies", json={"scenario": "summer", "budget_inr": 480000})
    assert res.status_code == 200
    body = res.json()
    assert "cost_optimal" in body and "balanced_mix" in body
    assert body["cost_optimal"]["spent_inr"] <= 480000
    assert body["balanced_mix"]["spent_inr"] <= 480000


def test_cool_walk_route_dijkstra():
    res = client.post(
        "/api/route",
        json={"scenario": "summer", "start_id": "r02c02", "end_id": "r17c17"},
    )
    assert res.status_code == 200
    body = res.json()
    assert len(body["fastest"]["coords"]) >= 10
    assert body["coolest"]["avg_temp_c"] <= body["fastest"]["avg_temp_c"] + 0.01


def test_manual_predict_applies_cooling():
    grid_res = client.get("/api/grid?scenario=summer").json()
    hot_cell = max(grid_res["cells"], key=lambda c: c["delta_t_c"])
    cid = hot_cell["id"]
    res = client.post(
        "/api/predict",
        json={"scenario": "summer", "placements": {cid: "pocket_park"}},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["spent_inr"] == 35000
    assert body["cells_after"][cid]["cooling_applied_c"] > 0.5
    assert body["roi_5yr"]["total_5yr_co2_tonnes"] > 0


def test_flood_and_combined_hazard_scores():
    res = client.get("/api/grid?scenario=summer&city=cp_delhi").json()
    c = res["cells"][0]
    assert "flood_risk_score" in c and "flood_risk_level" in c
    assert "combined_hazard_score" in c and "combined_hazard_tier" in c
    assert "flood_risk_cells" in res["summary"]


def test_pareto_frontier_returns_optimal_points():
    res = client.post("/api/pareto", json={"scenario": "summer", "budget_inr": 600000})
    assert res.status_code == 200
    body = res.json()
    assert len(body["points"]) >= 8
    assert body["optimal_count"] >= 1


def test_sensor_demo_and_validation_cycle():
    demo = client.post("/api/sensors/demo?city=cp_delhi&scenario=live")
    assert demo.status_code == 200
    val = client.get("/api/sensors?city=cp_delhi&scenario=live")
    assert val.status_code == 200
    body = val.json()
    assert body["count"] >= 4
    assert body["mae_c"] is not None
    client.delete("/api/sensors")


def test_satellite_csv_calibration():
    grid_res = client.get("/api/grid?scenario=summer").json()
    rows = ["lat,lon,observed_lst_c"]
    for c in grid_res["cells"][:5]:
        rows.append(f"{c['lat']},{c['lon']},{c['predicted_temp_c'] + 0.6:.2f}")
    res = client.post("/api/satellite/calibrate", json={"scenario": "summer", "csv_text": "\n".join(rows)})
    assert res.status_code == 200
    body = res.json()
    assert body["matched_points"] == 5
    assert body["rmse_after_c"] <= body["rmse_before_c"] + 0.01
    assert "LANDSAT/LC09" in body["gee_script"]


def test_satellite_gee_status():
    res = client.get("/api/satellite/status")
    assert res.status_code == 200
    body = res.json()
    assert "library_installed" in body
    assert "authenticated" in body
    assert "ready" in body


def test_mode_specific_interventions_catalog_and_flood_physics():
    cat = client.get("/api/interventions").json()
    assert set(cat["modes"].keys()) == {"temp", "flood", "combined", "health", "ndvi"}
    assert "cool_roof" not in cat["modes"]["flood"]["interventions"]
    assert "storm_drain" in cat["modes"]["flood"]["interventions"]

    grid = client.get("/api/grid?scenario=summer").json()
    sample = grid["cells"][0]
    assert sample["intervention_impacts"]["cool_roof"]["flood_drop_pts"] == 0.0
    assert sample["intervention_impacts"]["storm_drain"]["temp_drop_c"] == 0.0

    # Flood optimizer selects only drainage/infiltration actions and reduces flood risk without fake AC ROI
    flood_opt = client.post(
        "/api/optimize",
        json={"scenario": "summer", "mode": "flood", "budget_inr": 400000, "balanced_mix": True},
    )
    assert flood_opt.status_code == 200
    fb = flood_opt.json()
    assert fb["mode"] == "flood"
    assert len(fb["actions"]) > 0
    for act in fb["actions"]:
        assert act["intervention"] in {"storm_drain", "bioswale", "permeable_paving"}
    assert fb["impact"]["flood_risk_drop_avg"] > 0
    assert fb["roi_5yr"]["total_5yr_kwh_saved"] == 0


def test_health_ndvi_combined_modes_and_invalid_type_rejected():
    for mode, expected_set in (
        ("combined", {"rain_garden", "tree_bioswale", "green_roof"}),
        ("health", {"shade_canopy", "mist_kiosk", "cool_shelter"}),
        ("ndvi", {"native_trees", "pocket_meadow", "shrub_buffer"}),
    ):
        res = client.post(
            "/api/optimize",
            json={"scenario": "summer", "mode": mode, "budget_inr": 350000, "balanced_mix": True},
        )
        assert res.status_code == 200
        body = res.json()
        assert len(body["actions"]) > 0
        assert all(a["intervention"] in expected_set for a in body["actions"])

    bad = client.post("/api/predict", json={"scenario": "summer", "placements": {"r00c00": "fake_gadget"}})
    assert bad.status_code == 400


def test_grid_includes_hourly_preview_and_mode_aware_pareto():
    grid = client.get("/api/grid?scenario=live").json()
    assert isinstance(grid.get("hourly_preview"), list)
    assert len(grid["hourly_preview"]) >= 12
    assert "temp_c" in grid["hourly_preview"][0]

    pf = client.post("/api/pareto", json={"scenario": "summer", "mode": "flood", "budget_inr": 500000})
    assert pf.status_code == 200
    body = pf.json()
    assert body["mode"] == "flood"
    assert body["metric_key"] == "flood_risk_drop_avg"
    for pt in body["points"]:
        for kind in pt["placements"].values():
            assert kind in {"storm_drain", "bioswale", "permeable_paving"}

    # Realistic cost floor clamping prevents ₹5,000 pocket parks
    opt = client.post(
        "/api/optimize",
        json={"scenario": "summer", "mode": "temp", "budget_inr": 250000, "cost_overrides": {"pocket_park": 2000}},
    ).json()
    assert opt["costs_used"]["pocket_park"] >= 20000


def test_real_s2_ndvi_rainfall_scaling_street_routing_and_lst_benchmark():
    # Real 10m Sentinel-2 NDVI served on cached cities
    g_light = client.get("/api/grid?scenario=summer&city=cp_delhi&rainfall_mm_hr=20").json()
    g_burst = client.get("/api/grid?scenario=summer&city=cp_delhi&rainfall_mm_hr=150").json()
    assert "Sentinel-2" in g_light["ndvi_source"]
    assert g_burst["summary"]["flood_risk_cells"] > g_light["summary"]["flood_risk_cells"]

    # Street-snapped Cool-Walk uses real OSM walkable road graph
    rt = client.post(
        "/api/route",
        json={"city": "cp_delhi", "scenario": "summer", "start_id": "r02c02", "end_id": "r17c17"},
    ).json()
    assert rt["route_mode"] == "street_graph"
    assert len(rt["coolest"]["coords"]) >= 15

    # Dual ML benchmark includes real observed summer Landsat-9 LST suite
    mods = client.get("/api/models").json()
    assert mods["cities_trained"] == 7
    assert "loco_r2" in mods["models"][2]
    assert mods["satellite_lst_benchmark"]["rows"] >= 2000
    assert len(mods["satellite_lst_benchmark"]["models"]) == 3
