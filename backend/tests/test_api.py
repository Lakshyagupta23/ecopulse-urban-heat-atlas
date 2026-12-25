"""Pytest checks for EcoPulse backend API, physics, and optimizer."""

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


def test_grid_returns_400_cp_cells():
    for scenario in ("live", "plus3h", "summer"):
        res = client.get(f"/api/grid?scenario={scenario}")
        assert res.status_code == 200
        body = res.json()
        assert len(body["cells"]) == 400
        assert body["summary"]["peak_temp_c"] >= body["summary"]["mean_temp_c"]


def test_models_metrics_loaded():
    res = client.get("/api/models")
    assert res.status_code == 200
    body = res.json()
    assert len(body["models"]) == 4
    assert body["best_model_name"]
    assert len(body["feature_importance"]) > 5


def test_optimizer_respects_budget_and_cools():
    budget = 350000
    res = client.post("/api/optimize", json={"scenario": "summer", "budget_inr": budget})
    assert res.status_code == 200
    body = res.json()
    assert body["spent_inr"] <= budget
    assert len(body["actions"]) > 0
    assert body["impact"]["mean_temp_drop_c"] > 0
    assert body["impact"]["exposure_reduction_pct"] > 0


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
