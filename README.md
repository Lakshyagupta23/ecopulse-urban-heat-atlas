# EcoPulse - Hyperlocal Urban Heat-Island Atlas & Multi-Hazard Optimizer

A dual-theme (`Midnight Climate Radar` / `Daylight Porcelain`) civic climate-intelligence platform predicting `150 m x 150 m` urban heat, monsoon flood, heat-health, and canopy metrics, optimizing budgets across **5 problem-matched intervention modes**, routing shaded `Cool-Walk` paths, and calibrating against **real 30m Landsat-9 satellite thermal data** from Google Earth Engine.

## Key Features
- **5 Problem-Matched Intervention Modes (No Forced Cool Roofs in Flood Mode):**
  - **Heat (`temp`):** `Street Trees`, `Cool Roof`, `Pocket Park` (AC energy + CO2 ROI enabled)
  - **Flood (`flood`):** `Stormwater Drain`, `Bioswale Trench`, `Permeable Paving` (`0.0°C` fake cooling, `0` fake AC ROI)
  - **Heat+Flood (`combined`):** `Rain-Garden Park`, `Tree-Lined Bioswale`, `Green / Blue Roof`
  - **Health (`health`):** `Shade Canopy`, `Water & Mist Kiosk`, `Cool Rest Shelter` (pedestrian Heat Index relief)
  - **NDVI (`ndvi`):** `Native Canopy Trees`, `Pocket Meadow`, `Shrub Verge Buffer`
  - **Plan (`plan`):** Dynamically displays only the interventions placed on the map with matching legend pins.
- **7 Real Cities Pre-Cached Offline + Global Online Search:**
  - `Connaught Place, Delhi` (`2,623` buildings, `2,155` roads, `94` green areas)
  - `Indirapuram, Ghaziabad` (`3,406` buildings, `1,522` roads, `76` green areas)
  - `Hauz Khas & Deer Park, Delhi` (`3,707` buildings, `1,360` roads, `171` green areas)
  - `MG Road & Cubbon Park, Bengaluru` (`10,138` buildings, `2,304` roads, `291` green areas, `890-943 m` DEM)
  - `Pune, Maharashtra` (`6,604` buildings, `1,478` roads, `59` green areas, `535-573 m` DEM, Archive peak `41.5°C`)
  - `Hyderabad, Telangana` (`4,461` buildings, `1,627` roads, `20` green areas, `488-523 m` DEM, Archive peak `38.7°C`)
  - `Shillong, Meghalaya` (`667` buildings, `659` roads, `86` green areas, `1,393-1,547 m` DEM, Archive peak `27.9°C`)
  - Plus **Globe icon** global city search via free **OpenStreetMap Nominatim** with strict real Overpass landmark extraction, single-call `10x10` DEM interpolation, `timezone=auto`, and Open-Meteo Archive summer peaks (no silent fake fallbacks).
- **2D + Theme-Matched 3D Explorer:**
  - `2D` Leaflet (`CARTO` + free `Esri World Imagery` satellite via compact basemap selector) with **Before / Wipe / After Split Curtain** and **24-Hour Time-Lapse Scrubber**.
  - `3D` **`MapLibre GL` + `OpenFreeMap`** (`dark` style in dark mode, `liberty` in light mode) with real extruded OpenStreetMap buildings (`12m` default where height tag is absent) and draped hazard/route layers.
- **4-Model ML Benchmark (`9,360` samples):** `PyTorch MLP` (`R²=0.9122`, `RMSE=0.1438°C`), `HistGradientBoosting` (`R²=0.9048`, served live), `Random Forest` (`0.8906`), `Ridge` (`0.8135`). Trained on the Connaught Place seasonal dataset and applied zero-shot to other cities.
- **Real Landsat-9 Satellite Calibration (184 Scenes Across All 7 Cities):** Google Earth Engine (`LANDSAT/LC09/C02/T1_L2`) 30m thermal LST bias correction cached offline for all 7 cities (`RMSE 1.05°C - 1.92°C`, spatial Pearson `r_LST = +0.11` to `+0.55`).
- **Actionable Planning Suite:** Greedy budget optimizer with realistic engineering cost floors, **Compare** (Cost-Optimal vs. Balanced Mix), **Mode-Aware Pareto Frontier**, **Action Guide** playbook, **Heat-Health Advisory**, **`Cool-Walk` Dijkstra Route Finder** with **Open in Google Maps**, **CSV export**, and printable 1-page **Action Brief**. *(Optional hardware ingestion API remains live at `POST /api/sensors/ingest` for future ESP32 + DHT22 sensors.)*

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
python -m pytest backend/tests/test_api.py -v   # 17/17 passing
cd frontend && npm run build
```

## Optional Live Google Earth Engine Auth
```powershell
python -m pip install earthengine-api
python -m ee.cli.eecli --project=YOUR_GCP_PROJECT_ID authenticate --auth_mode=notebook --scopes=https://www.googleapis.com/auth/earthengine
```
*(All 4 cities already ship with cached Landsat-9 observations in `data/gee_*_lst.json` for offline demos.)*

## Scientific Honesty Note
Geospatial morphology (`OSM`), elevation (`Open-Meteo 90m DEM`), weather (`Open-Meteo`), and calibration thermal LST (`Landsat-9`) are real observed inputs. High-resolution `150 m` hourly heat labels use a literature-calibrated surface energy-balance proxy (`0.14°C` noise floor). Flood risk uses a DEM sink and impervious-runoff proxy (without municipal pipe schematics), and NDVI is a morphology-derived proxy calibrated against Landsat-9 rather than live Sentinel-2 imagery.
