# EcoPulse - Connaught Place Urban Heat-Island Nowcaster & Cooling Optimizer

A hyperlocal urban heat-island (UHI) forecasting and spatial cooling optimization mini project focused on **Connaught Place, New Delhi** (`3 km x 3 km`, `20 x 20 = 400` micro-grid cells at ~`150 m x 150 m`).

## What It Does
- **Real Geospatial & Weather Fusion:** Combines real `OpenStreetMap Overpass` morphology (`2,623` buildings, `2,155` roads, `94` green areas, `2` water features) with `Open-Meteo` terrain elevation (`90m DEM`) and live/hourly weather, cached under `data/` so demos work offline.
- **4-Model ML Benchmark:** Compares `Ridge Regression`, `Random Forest`, `HistGradientBoosting`, and a `PyTorch MLP` across `9,360` spatiotemporal samples with permutation feature importance.
- **Interactive Thermal Map & Scenarios:** Toggle `Live Now`, `+3h Nowcast`, and `Summer Peak 43°C` stress test across 5 map layers on a light CartoDB Positron `Leaflet` canvas.
- **Spatial Budget Optimizer:** Places `Street Trees`, `Cool Roofs`, and `Pocket Parks` via a greedy marginal cooling-gain-per-INR algorithm with orthogonal neighbor spillover effects.

## Quick Start
```powershell
# 1. Backend API (from EcoPulse/backend)
python -m uvicorn main:app --host 127.0.0.1 --port 8000

# 2. Frontend (from EcoPulse/frontend)
npm install
npm run dev
```
Open `http://127.0.0.1:5173`.

## Refreshing Data / Retraining Models
```powershell
python backend/data_pipeline.py   # Re-fetch OSM + Open-Meteo cache
python backend/train_models.py    # Retrain & update backend/artifacts/
python -m pytest backend/tests/test_api.py -v
```

## Project Structure
- `docs/` - Project documentation (`prd.md`, `architecture.md`, `rules.md`, `design.md`, `tasks.md`, `memory.md`)
- `data/` - Cached Connaught Place grid, weather JSON, and training dataset CSV
- `backend/` - Data pipeline, physics proxy, ML training, optimizer, FastAPI server, and pytest checks
- `frontend/` - `React + Vite + TypeScript + Leaflet` Civic Climate Atlas UI
- `deliverables/` - Generated academic report (`.docx`) and presentation deck (`.pptx`)

## Data Honesty Note
Inputs (`OSM` morphology, `Open-Meteo` elevation & weather) are real. Because public 150 m street-level sensor networks do not exist for every Connaught Place block, training targets use a literature-grounded urban surface energy-balance proxy calibrated with albedo, evapotranspiration, urban canyon storage, wind flushing, and `+3h` thermal lag (plus `0.14°C` micro-sensor noise).
