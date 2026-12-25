# EcoPulse - Hyperlocal Urban Heat-Island Atlas & Cooling Optimizer

A dual-theme (`Midnight Climate Radar` / `Daylight Porcelain`) civic climate-intelligence platform predicting `150 m x 150 m` urban heat and monsoon flood risk, optimizing cooling budgets across Pareto trade-offs, routing shaded `Cool-Walk` paths, and validating against **real 30m Landsat-9 satellite thermal data** from Google Earth Engine.

## Key Features
- **4 Real Cities Pre-Cached Offline + Global Online Search:**
  - `Connaught Place, Delhi` (`2,623` buildings, `2,155` roads, `94` green areas)
  - `Indirapuram / IPEC, Ghaziabad` (`3,406` buildings, `1,522` roads, `76` green areas)
  - `Hauz Khas & Deer Park, Delhi` (`3,707` buildings, `1,360` roads, `171` green areas)
  - `MG Road & Cubbon Park, Bengaluru` (`10,138` buildings, `2,304` roads, `291` green areas)
  - Plus **Globe icon** global city search via free **OpenStreetMap Nominatim** (`GET /api/geocode`) with graceful Overpass fallback.
- **2D + Real 3D Extruded Explorer:**
  - `2D` Leaflet (`CARTO Positron / Voyager / Dark Matter` + free `Esri World Imagery` satellite) with **Before / After Draggable Split Wipe** and **24-Hour Time-Lapse Scrubber**.
  - `3D` **`MapLibre GL` + `OpenFreeMap`** real extruded OpenStreetMap buildings with draped heat/flood/NDVI layers and `Cool-Walk` routes (`Orbit 3D` + right-drag tilt/rotate).
- **4-Model ML Benchmark (`9,360` samples):** `PyTorch MLP` (`R²=0.9122`, `RMSE=0.1438°C`), `HistGradientBoosting` (`R²=0.9048`, served live), `Random Forest` (`0.8906`), `Ridge` (`0.8135`).
- **Real Landsat-9 Satellite Calibration (119 Scenes Cached):** Verified Google Earth Engine (`LANDSAT/LC09/C02/T1_L2`) 30m thermal LST + NDVI bias correction across all 4 cities (`RMSE 8.08°C -> 1.58°C` on CP, `8.13°C -> 0.98°C` on Ghaziabad).
- **Actionable Planning Suite:** Greedy budget optimizer with custom ₹ costs, **Cost-Optimal vs. Balanced Mix** comparison, **Multi-Objective Pareto Frontier**, **5-Year AC/CO₂ ROI**, **Heat-Health Advisory**, **Monsoon Flood + Combined Hazard** (90m DEM), **`Cool-Walk` Dijkstra Route Finder** with 1-click **Open in Google Maps**, **CSV & Printable 1-Page PDF Brief**, and **`ESP32 + DHT22`** sensor ingest API (`/api/sensors/ingest` + firmware snippet).

## Team
- **Lakshya Gupta** (`2300301530072`)
- **Sthal Pathak** (`2300301530128`)
- **Supervisor:** Dr. Mamta Bisht
- Inderprastha Engineering College, Ghaziabad (AKTU, Lucknow) - B.Tech CSE (AI & ML), Session 2026-2027

## Quick Start
```powershell
# 1. Backend API (from EcoPulse/backend)
python -m uvicorn main:app --host 127.0.0.1 --port 8000

# 2. Frontend (from EcoPulse/frontend)
copy .env.example .env.local   # Optional: add free VITE_CARTO_API_KEY
npm install
npm run dev
```
Open **`http://127.0.0.1:5173`**.

## Tests & Build
```powershell
python -m pytest backend/tests/test_api.py -v   # 14/14 passing
cd frontend && npm run build
```

## Optional Live Google Earth Engine Auth
```powershell
python -m pip install earthengine-api
python -m ee.cli.eecli --project=YOUR_GCP_PROJECT_ID authenticate --auth_mode=notebook --scopes=https://www.googleapis.com/auth/earthengine
```
*(All 4 cities already ship with cached Landsat-9 observations in `data/gee_*_lst.json` for offline demos.)*

## Scientific Honesty Note
Geospatial morphology (`OSM`), elevation (`Open-Meteo 90m DEM`), weather (`Open-Meteo`), and calibration thermal LST (`Landsat-9`) are real observed inputs. High-resolution `150 m` hourly training labels use a literature-calibrated surface energy-balance proxy (`0.14°C` noise floor); the `ESP32` demo batch is clearly labeled `Simulated Demo`.
