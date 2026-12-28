# EcoPulse - System Architecture

## 1. High-Level Flow
```text
[OpenStreetMap Overpass API]   [Open-Meteo Elevation + Forecast API]
            \                              /
             v                            v
     backend/data_pipeline.py  (with offline local cache in data/)
             |
             v
     data/cp_grid.json  (400 cells: lat/lon bounds, OSM morphology, elev)
     data/cp_weather.json (hourly current + forecast + summer preset)
             |
             v
     backend/train_models.py
     (Physics-calibrated UHI + 3h thermal inertia target generator ->
      Train/Val split -> Ridge, RandomForest, HistGradientBoosting, PyTorch MLP)
             |
             v
     backend/artifacts/ (best_model.joblib, model_metrics.json, feature_importance.json)
             |
             v
     backend/main.py (FastAPI REST API)
       - GET  /api/health
       - GET  /api/grid?scenario=live|plus3h|summer
       - GET  /api/weather
       - GET  /api/models
       - POST /api/predict
       - POST /api/optimize
             |
             v
     frontend/ (React + Vite + TypeScript + Leaflet)
       - Civic Climate Atlas Light UI
       - Interactive CartoDB Positron map + GeoJSON thermal grid layer
       - Cell inspector, layer switcher, scenario bar, budget optimizer
       - Model benchmark & data-provenance modal/drawer
```

## 2. Directory Layout
```text
EcoPulse/
  docs/             # Architecture documentation
  data/             # Cached real CP OSM grid, weather JSON, processed CSV
  backend/
    artifacts/      # Saved trained model + evaluation metrics JSON
    data_pipeline.py
    physics_model.py
    train_models.py
    optimizer.py
    main.py
    tests/
  frontend/         # Vite + React + TypeScript + Leaflet app
  deliverables/     # Generated .docx report and .pptx deck
  README.md
```

## 3. Data & Feature Engineering
Each of the `400` grid cells (`~150 m x 150 m`) stores:
- `building_density` (`0-1`): fraction of cell covered by OSM building footprints
- `road_impervious` (`0-1`): impervious surface ratio estimated from road lengths & building density
- `green_cover` (`0-1`): fraction covered by OSM parks, grass, trees, leisure gardens
- `water_proximity` (`0-1`): decayed inverse distance to nearest water body
- `elevation_m`: terrain elevation from Open-Meteo Elevation API
- `central_canyon_index` (`0-1`): proxy for urban canyon heat trapping based on dense radial clusters
- `exposure_weight` (`0.2-1.0`): relative pedestrian/commercial exposure proxy (higher around Rajiv Chowk, Inner Circle, radial roads)

## 4. Scientific Honesty of Target Labels
Because New Delhi does not publish a 150 m public sensor network for Connaught Place, training targets are generated using a **literature-grounded urban surface energy-balance proxy** combining real OSM morphology + real Open-Meteo hourly weather (albedo storage, evapotranspiration cooling, wind flushing, nocturnal canyon heat retention, and +3h thermal lag) plus realistic micro-sensor noise. In production, municipal IoT stations or Landsat-9/Sentinel-2 LST replace this target directly with zero architecture changes.

## 5. Optimization Algorithm
Greedy marginal-benefit knapsack (`backend/optimizer.py`):
- Candidate actions per cell: `tree` (`₹12,000`), `cool_roof` (`₹18,000`), `pocket_park` (`₹35,000`).
- Eligibility rules: `cool_roof` requires `building_density >= 0.15`; `pocket_park` requires `green_cover <= 0.70`; `tree` applicable where `green_cover <= 0.85`.
- Spillover: Each placed intervention also transfers a fraction (`0.20` for trees/parks, `0.08` for cool roofs) of cooling to its 4 orthogonal neighbors.
- Objective: Maximize `sum(cooling_deg_C * exposure_weight) / cost_inr` while remaining within total budget, then re-evaluate full grid risk vs. baseline.
