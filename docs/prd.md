# EcoPulse - Product Requirements Document (PRD)

> **Project:** `EcoPulse: Hyperlocal Urban Heat-Island Nowcaster & Cooling Optimizer`  
> **Target Zone:** Connaught Place, New Delhi, India (`28.6180°N - 28.6450°N`, `77.2015°E - 77.2320°E`, ~3 km x 3 km)  
> **Grid Resolution:** `20 x 20 = 400` cells (~`150 m x 150 m` per cell)  
> **Type:** B.Tech AIML Mini Project (Submission Target: 2026-12-26)  
> **Deliverables:** Working Web App, ML Training & Benchmark Pipeline, PowerPoint Deck (`.pptx`), Template-Matched Report (`.docx`)

## 1. Problem Statement
City-wide weather forecasts report a single temperature for all of New Delhi, masking dangerous block-level temperature spikes caused by dense concrete, asphalt ring roads, low tree canopy, and limited air circulation. Urban planners and students lack an accessible, explainable tool that predicts **hyperlocal heat risk 3 hours ahead** and recommends **where cooling interventions yield the maximum temperature reduction per rupee**.

## 2. Solution Overview
`EcoPulse` fuses free, no-key real-world geospatial and meteorological feeds (`OpenStreetMap Overpass` land morphology + `Open-Meteo` elevation and hourly weather) over a `400`-cell Connaught Place micro-grid. It benchmarks multiple ML models (`Ridge`, `RandomForest`, `HistGradientBoosting`, and a `PyTorch` MLP) to nowcast `+3h` cell-level heat anomalies and runs a greedy spatial optimization engine to place **Street Trees**, **Cool Roofs**, and **Pocket Parks** under a configurable budget.

## 3. Core Features (MVP Scope)
1. **Real Cached Geospatial Grid:** `20 x 20` grid over Connaught Place with real OSM building density, road/impervious ratio, green/park coverage, water proximity, and Open-Meteo terrain elevation (cached locally for offline demo reliability).
2. **Weather Scenario Switcher:**
   - Live / Cached Current Conditions (`Open-Meteo` real Delhi weather)
   - `+3h` Nowcast view
   - **Summer Heatwave Stress Test** (`43.0°C`, `900 W/m²` solar radiation, simulating peak May Delhi conditions)
3. **Interactive Thermal Map (`Leaflet`):** Toggle layers (`Heat Index`, `Heat Anomaly ΔT`, `Building Density`, `Green Cover`, `Optimal Plan`), inspect any individual cell with exact morphology and predicted cooling potential.
4. **Intervention Simulator & Budget Optimizer:**
   - Manual cell click to place `Street Trees`, `Cool Roofs`, or `Pocket Parks`
   - Auto-optimize button using greedy marginal cooling-gain per unit cost under a user-selected budget (`₹1L` to `₹20L`)
   - Live Before vs. After impact summary (`Peak Temp Drop`, `Avg Drop`, `High-Risk Cells Mitigated`, `Exposure Reduction %`)
5. **Model Benchmark & Transparency Panel:** Live display of real trained metrics (`MAE`, `RMSE`, `R²`, inference time), feature importances, and explicit data provenance (real inputs vs. physics-calibrated proxy target labels).
6. **Academic Deliverables:**
   - `.docx` report strictly matching `IPEC / AKTU` Mini Project template formatting and chapters
   - `.pptx` presentation deck summarizing problem, architecture, data, ML results, optimizer demo, and future scope

## 4. Non-Goals
- Paid APIs or Google Earth Engine account approval dependencies
- Claiming raw satellite thermal ground-truth when using physics-calibrated proxy targets (explicit honesty is a core requirement)
- Multi-city national coverage in v1 (cleanly architected so new bounding boxes can be added later)

## 5. Success Criteria
- Zero runtime crashes during live or offline demo (`data/` cache included)
- Best ML model achieves strong `R²` (`> 0.90` on physics-calibrated holdout) and beats linear baseline on `MAE`/`RMSE`
- Optimizer demonstrably reduces peak heat risk more per rupee than uniform/random placement
- Visually polished, responsive UI verified in a real browser with zero console errors
- Clean `.docx` report and `.pptx` deck generated and visually checked
