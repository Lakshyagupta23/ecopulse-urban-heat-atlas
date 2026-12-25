# EcoPulse - Design System (`Civic Climate Atlas`)

## 1. Visual Direction
A light, daylight-first **Civic Climate Atlas** inspired by modern municipal urban-planning tools (Bloomberg CityLab, Felt, Mapbox Studio Light). Clean warm-paper surfaces let the thermal cartography speak without generic dark-mode neon clutter.

## 2. Color Tokens
- **Paper Canvas:** `--bg-canvas: #F6F4EF`
- **Panel Surface:** `--bg-surface: #FFFFFF`
- **Muted Surface:** `--bg-subtle: #EFECE5`
- **Hairline Border:** `--border-hairline: #DDD8CE`
- **Primary Ink:** `--ink-primary: #141A21`
- **Secondary Ink:** `--ink-secondary: #4D5866`
- **Muted Ink:** `--ink-muted: #75808E`
- **Brand Accent (Cool Botanical Teal):** `--accent-teal: #1B6B5F`
- **Brand Accent Soft:** `--accent-teal-soft: #E4F2EF`
- **Thermal Scale:**
  - Cool / Safe: `#2A8C7D`
  - Mild: `#7EB06E`
  - Warm: `#E3B23C`
  - High Risk: `#DC6B34`
  - Extreme Heat: `#A62C2B`

## 3. Typography
- **Display & UI:** `Plus Jakarta Sans` (fallback: `system-ui, sans-serif`)
- **Numeric / Coordinates / Metrics:** `JetBrains Mono` (tabular numerals for clean alignment)

## 4. Layout Structure
- **Top Bar (`56px`):** Brand mark (`EcoPulse`), target zone chip (`Connaught Place, Delhi`), weather scenario segmented toggle (`Live Now`, `+3h Nowcast`, `Summer Peak 43°C`), data status pill, and `Model & Data` trigger button.
- **Main Workspace (`calc(100vh - 56px)`):**
  - **Left Compact Rail (`340px`, scrollable):** KPI summary row (`Peak`, `Mean`, `High-Risk Cells`), Map Layer selector pills, Budget Optimizer controls (budget slider + `Auto-Optimize` / `Reset` buttons + Before/After impact card), and Selected Cell Inspector with manual intervention buttons (`Street Trees`, `Cool Roof`, `Pocket Park`).
  - **Right Primary Canvas (full remaining area):** Full-bleed `Leaflet` light basemap (`CartoDB Positron`) with crisp interactive `20x20` thermal GeoJSON grid, floating compact color legend, and subtle hover tooltip.
- **Model & Provenance Drawer:** Clean overlay panel showing real model benchmark table (`Ridge`, `RandomForest`, `HistGradientBoosting`, `PyTorch MLP`), feature importance horizontal bars, optimizer logic summary, and explicit honesty note on inputs vs. proxy targets.

## 5. Interaction Rules
- Crisp transitions (`150ms-200ms ease`) with zero distracting gimmicks.
- Distinct selected-cell outline (`2.5px` ink border) and subtle dashed hatch/marker on cells with applied cooling interventions.
- Responsive collapse on narrow screens (`<= 900px`) stacking map above control panel cleanly.
