"""Problem-matched urban intervention catalog for EcoPulse.

Maps each hazard/planning mode to three domain-accurate interventions instead
of forcing heat-only actions (like cool roofs) onto flood, health, or NDVI views.
Every impact formula is transparent and returns zero for unrelated hazards
(for example, a stormwater drain cuts flood risk without pretending to cool air).
"""

from __future__ import annotations

from typing import Dict, List, Mapping, Sequence

from physics_model import intervention_cooling_c

MODE_META: Dict[str, Dict[str, object]] = {
    "temp": {
        "label": "Heat",
        "title": "Urban Heat Cooling Plan",
        "short_desc": "Shade, albedo, and de-paving actions that lower air and surface heat.",
        "metric_key": "temp_drop_c",
        "metric_label": "Air Cooling",
        "interventions": ["tree", "cool_roof", "pocket_park"],
    },
    "flood": {
        "label": "Flood",
        "title": "Monsoon Drainage & Runoff Plan",
        "short_desc": "Stormwater drainage and permeable infiltration built for low-lying sinks.",
        "metric_key": "flood_drop_pts",
        "metric_label": "Flood Risk Drop",
        "interventions": ["storm_drain", "bioswale", "permeable_paving"],
    },
    "combined": {
        "label": "Heat+Flood",
        "title": "Dual Heat & Flood Resilience Plan",
        "short_desc": "Nature-based sponge interventions that cool air and detain stormwater together.",
        "metric_key": "combined_drop_pts",
        "metric_label": "Hazard Drop",
        "interventions": ["rain_garden", "tree_bioswale", "green_roof"],
    },
    "health": {
        "label": "Health",
        "title": "Pedestrian Heat-Health Relief Plan",
        "short_desc": "Direct physiological protection where footfall and heat index peak.",
        "metric_key": "hi_drop_c",
        "metric_label": "Feels-Like Drop",
        "interventions": ["shade_canopy", "mist_kiosk", "cool_shelter"],
    },
    "ndvi": {
        "label": "NDVI",
        "title": "Urban Greening & Canopy Plan",
        "short_desc": "Layered planting actions that lift vegetation cover and NDVI.",
        "metric_key": "ndvi_gain",
        "metric_label": "NDVI Gain",
        "interventions": ["native_trees", "pocket_meadow", "shrub_buffer"],
    },
}

MODE_ORDER: List[str] = ["temp", "flood", "combined", "health", "ndvi"]

# Legacy alias list kept for backward compatibility
HEAT_DEFAULT_KINDS = ["tree", "cool_roof", "pocket_park"]

INTERVENTION_CATALOG: Dict[str, Dict[str, object]] = {
    # --- Heat (Urban Heat Island) ---
    "tree": {
        "mode": "temp",
        "label": "Street Trees",
        "short_label": "Trees",
        "action_verb": "Plant street trees",
        "cost_inr": 12000,
        "min_cost_inr": 6000,
        "spillover": 0.22,
        "max_green": 0.85,
        "min_building": 0.0,
        "description": "Shade canopy cluster (~10 mature-equivalent native trees) cooling footpaths.",
        "primary_metric": "temp_drop_c",
        "color_key": "tree",
        "ac_kwh_yr": 620.0,
        "co2_bio_kg_yr": 52.5,
    },
    "cool_roof": {
        "mode": "temp",
        "label": "Cool Roof",
        "short_label": "Cool Roof",
        "action_verb": "Apply cool roof",
        "cost_inr": 18000,
        "min_cost_inr": 10000,
        "spillover": 0.08,
        "max_green": 1.0,
        "min_building": 0.14,
        "description": "High-albedo reflective roof coating (SRI >= 90) cutting rooftop solar gain.",
        "primary_metric": "temp_drop_c",
        "color_key": "cool_roof",
        "ac_kwh_yr": 2150.0,
        "co2_bio_kg_yr": 0.0,
    },
    "pocket_park": {
        "mode": "temp",
        "label": "Pocket Park",
        "short_label": "Park",
        "action_verb": "Build pocket park",
        "cost_inr": 35000,
        "min_cost_inr": 20000,
        "spillover": 0.28,
        "max_green": 0.70,
        "min_building": 0.0,
        "description": "De-paved shaded mini-plaza replacing heat-trapping concrete with soil and canopy.",
        "primary_metric": "temp_drop_c",
        "color_key": "pocket_park",
        "ac_kwh_yr": 2800.0,
        "co2_bio_kg_yr": 165.0,
    },
    # --- Flood (Monsoon Waterlogging) ---
    "storm_drain": {
        "mode": "flood",
        "label": "Stormwater Drain",
        "short_label": "Drain",
        "action_verb": "Upgrade storm drain",
        "cost_inr": 22000,
        "min_cost_inr": 12000,
        "spillover": 0.20,
        "max_green": 1.0,
        "min_building": 0.0,
        "description": "High-capacity grate inlet and desilted culvert clearing low-lying road sinks.",
        "primary_metric": "flood_drop_pts",
        "color_key": "drain",
        "ac_kwh_yr": 0.0,
        "co2_bio_kg_yr": 0.0,
    },
    "bioswale": {
        "mode": "flood",
        "label": "Bioswale Trench",
        "short_label": "Bioswale",
        "action_verb": "Build bioswale trench",
        "cost_inr": 18000,
        "min_cost_inr": 10000,
        "spillover": 0.18,
        "max_green": 0.85,
        "min_building": 0.0,
        "description": "Planted kerbside infiltration trench capturing sheet runoff before pooling.",
        "primary_metric": "flood_drop_pts",
        "color_key": "bioswale",
        "ac_kwh_yr": 0.0,
        "co2_bio_kg_yr": 28.0,
    },
    "permeable_paving": {
        "mode": "flood",
        "label": "Permeable Paving",
        "short_label": "Porous Pave",
        "action_verb": "Lay permeable pavers",
        "cost_inr": 28000,
        "min_cost_inr": 15000,
        "spillover": 0.12,
        "max_green": 0.78,
        "min_building": 0.0,
        "description": "Open-joint interlocking pavers over gravel sub-base replacing sealed asphalt.",
        "primary_metric": "flood_drop_pts",
        "color_key": "paving",
        "ac_kwh_yr": 0.0,
        "co2_bio_kg_yr": 0.0,
    },
    # --- Heat + Flood (Dual Resilience) ---
    "rain_garden": {
        "mode": "combined",
        "label": "Rain-Garden Park",
        "short_label": "Rain Garden",
        "action_verb": "Build rain-garden park",
        "cost_inr": 38000,
        "min_cost_inr": 22000,
        "spillover": 0.26,
        "max_green": 0.72,
        "min_building": 0.0,
        "description": "Sunken vegetated plaza cooling pedestrians while detaining monsoon runoff.",
        "primary_metric": "combined_drop_pts",
        "color_key": "rain_garden",
        "ac_kwh_yr": 2400.0,
        "co2_bio_kg_yr": 150.0,
    },
    "tree_bioswale": {
        "mode": "combined",
        "label": "Tree-Lined Bioswale",
        "short_label": "Tree Swale",
        "action_verb": "Add tree bioswale",
        "cost_inr": 24000,
        "min_cost_inr": 14000,
        "spillover": 0.22,
        "max_green": 0.85,
        "min_building": 0.0,
        "description": "Street canopy paired with depressed infiltration beds along hot flooded roads.",
        "primary_metric": "combined_drop_pts",
        "color_key": "bioswale",
        "ac_kwh_yr": 720.0,
        "co2_bio_kg_yr": 65.0,
    },
    "green_roof": {
        "mode": "combined",
        "label": "Green / Blue Roof",
        "short_label": "Green Roof",
        "action_verb": "Install green roof",
        "cost_inr": 32000,
        "min_cost_inr": 20000,
        "spillover": 0.10,
        "max_green": 1.0,
        "min_building": 0.14,
        "description": "Vegetated detention roof cutting rooftop heat and slowing rainwater discharge.",
        "primary_metric": "combined_drop_pts",
        "color_key": "green_roof",
        "ac_kwh_yr": 1850.0,
        "co2_bio_kg_yr": 42.0,
    },
    # --- Health (Direct Human Heat-Stress Relief) ---
    "shade_canopy": {
        "mode": "health",
        "label": "Shade Canopy",
        "short_label": "Shade",
        "action_verb": "Install shade canopy",
        "cost_inr": 16000,
        "min_cost_inr": 10000,
        "spillover": 0.12,
        "max_green": 1.0,
        "min_building": 0.0,
        "description": "High-UV tensile pergola / arcade shading exposed crossings and bus stops.",
        "primary_metric": "hi_drop_c",
        "color_key": "canopy",
        "ac_kwh_yr": 0.0,
        "co2_bio_kg_yr": 0.0,
    },
    "mist_kiosk": {
        "mode": "health",
        "label": "Water & Mist Kiosk",
        "short_label": "Mist Kiosk",
        "action_verb": "Add water & mist kiosk",
        "cost_inr": 22000,
        "min_cost_inr": 14000,
        "spillover": 0.15,
        "max_green": 1.0,
        "min_building": 0.0,
        "description": "Chilled drinking-water station with fine evaporative misting for peak hours.",
        "primary_metric": "hi_drop_c",
        "color_key": "mist",
        "ac_kwh_yr": 0.0,
        "co2_bio_kg_yr": 0.0,
    },
    "cool_shelter": {
        "mode": "health",
        "label": "Cool Rest Shelter",
        "short_label": "Shelter",
        "action_verb": "Set up cool shelter",
        "cost_inr": 30000,
        "min_cost_inr": 18000,
        "spillover": 0.18,
        "max_green": 1.0,
        "min_building": 0.0,
        "description": "Ventilated shaded rest hub with ORS/seating for workers, seniors, and commuters.",
        "primary_metric": "hi_drop_c",
        "color_key": "shelter",
        "ac_kwh_yr": 0.0,
        "co2_bio_kg_yr": 0.0,
    },
    # --- NDVI (Vegetation & Canopy Expansion) ---
    "native_trees": {
        "mode": "ndvi",
        "label": "Native Canopy Trees",
        "short_label": "Canopy",
        "action_verb": "Plant native canopy",
        "cost_inr": 14000,
        "min_cost_inr": 8000,
        "spillover": 0.18,
        "max_green": 0.85,
        "min_building": 0.0,
        "description": "Multi-species Neem, Jamun, and Peepal cluster maximizing leaf area index.",
        "primary_metric": "ndvi_gain",
        "color_key": "tree",
        "ac_kwh_yr": 640.0,
        "co2_bio_kg_yr": 60.0,
    },
    "pocket_meadow": {
        "mode": "ndvi",
        "label": "Pocket Meadow",
        "short_label": "Meadow",
        "action_verb": "Seed pocket meadow",
        "cost_inr": 20000,
        "min_cost_inr": 10000,
        "spillover": 0.14,
        "max_green": 0.78,
        "min_building": 0.0,
        "description": "Dense native grasses and pollinators replacing bare dust/concrete patches.",
        "primary_metric": "ndvi_gain",
        "color_key": "meadow",
        "ac_kwh_yr": 180.0,
        "co2_bio_kg_yr": 48.0,
    },
    "shrub_buffer": {
        "mode": "ndvi",
        "label": "Shrub Verge Buffer",
        "short_label": "Shrubs",
        "action_verb": "Plant shrub buffer",
        "cost_inr": 9000,
        "min_cost_inr": 5000,
        "spillover": 0.10,
        "max_green": 0.90,
        "min_building": 0.0,
        "description": "Compact roadside hedge and soil verge trapping dust and greening medians.",
        "primary_metric": "ndvi_gain",
        "color_key": "shrub",
        "ac_kwh_yr": 0.0,
        "co2_bio_kg_yr": 22.0,
    },
}

HOW_TO_DEPLOY_BY_KIND: Dict[str, Dict[str, str]] = {
    "tree": {
        "title": "Street Trees (~10 Mature-Eq. Shade Cluster)",
        "where": "South and west sides of footpaths, parking margins, and wide road dividers.",
        "how": "Plant native drought-hardy species (Neem, Amaltas, Jamun, Peepal) at 6-8 m spacing in 1.5 m permeable pits.",
        "timeline": "2-4 weeks to plant; partial shade in 2 yrs, peak cooling in 5-7 yrs.",
        "maintenance": "Drip/manual watering first 2 summers plus annual dry-branch pruning.",
    },
    "cool_roof": {
        "title": "Cool Reflective Roof Coating (SRI >= 90)",
        "where": "Flat concrete rooftops of dense commercial blocks, offices, and market corridors.",
        "how": "Clean and waterproof the slab, then apply 2 coats of white elastomeric reflective paint or lime finish.",
        "timeline": "3-7 days per block; immediate thermal relief on Day 1.",
        "maintenance": "Rinse accumulated dust before May peak heat; recoat every 4-5 years.",
    },
    "pocket_park": {
        "title": "De-Paved Permeable Pocket Park",
        "where": "Underused concrete corners, wide plaza islands, and high-footfall transit edges.",
        "how": "Replace dark asphalt with interlocking permeable pavers, raised planters, native canopy trees, and seating.",
        "timeline": "6-10 weeks civil + planting work; high immediate pedestrian relief.",
        "maintenance": "Shared municipal / RWA upkeep for irrigation and litter clearing.",
    },
    "storm_drain": {
        "title": "High-Capacity Stormwater Drain / Culvert",
        "where": "Local DEM low-elevation depressions, underpasses, and junction ponding spots.",
        "how": "Install kerb-cut steel grating inlets with silt traps linked to a desilted collector drain pipe.",
        "timeline": "2-5 weeks civil work; immediate protection at first monsoon downpour.",
        "maintenance": "Mandatory pre-monsoon desilting (May-June) and post-storm grate clearing.",
    },
    "bioswale": {
        "title": "Vegetated Kerbside Bioswale Trench",
        "where": "Road shoulders, median strips, and parking perimeters uphill of waterlogging points.",
        "how": "Excavate a 45-60 cm shallow channel with gravel filter layer, sandy soil, and hardy grasses/sedges.",
        "timeline": "2-4 weeks; captures runoff immediately, stabilizes within 1 monsoon.",
        "maintenance": "Clear trapped plastic/debris from inlet cuts and trim grasses twice a year.",
    },
    "permeable_paving": {
        "title": "Permeable Interlocking Paving",
        "where": "Surface parking bays, plazas, service lanes, and wide pedestrian aprons.",
        "how": "Remove impermeable asphalt and lay open-joint concrete blocks over compacted crushed-stone reservoir.",
        "timeline": "3-6 weeks per block; cuts surface runoff immediately.",
        "maintenance": "Periodic vacuum sweeping or pressure flushing to prevent silt clogging.",
    },
    "rain_garden": {
        "title": "Sunken Rain-Garden Pocket Park",
        "where": "High-heat, flood-prone plaza pockets and wide Metro/market aprons.",
        "how": "Grade a shallow bowl 20-35 cm below street level with native water-tolerant shade trees and overflow grate.",
        "timeline": "6-10 weeks; dual cooling + storm detention active after first season.",
        "maintenance": "Clear overflow grate pre-monsoon and irrigate during dry winter months.",
    },
    "tree_bioswale": {
        "title": "Tree-Lined Stormwater Bioswale",
        "where": "Arterial road verges combining heavy asphalt runoff and zero footpath shade.",
        "how": "Connect consecutive tree pits via depressed gravel-soil trenches taking roof/road kerb runoff directly to roots.",
        "timeline": "3-5 weeks civil + planting; runoff relief Day 1, canopy growth over 3-5 yrs.",
        "maintenance": "Clean inlet notches before rains and prune low branches for pedestrian clearance.",
    },
    "green_roof": {
        "title": "Extensive Green / Blue Detention Roof",
        "where": "Structurally checked flat roofs on institutional and commercial buildings.",
        "how": "Install waterproof root barrier, drainage detention tray, lightweight substrate, and drought-tolerant sedums.",
        "timeline": "3-6 weeks after structural audit; cuts heat flux and delays storm peaks.",
        "maintenance": "Inspect roof drains quarterly and weed/irrigate lightly during heatwaves.",
    },
    "shade_canopy": {
        "title": "High-UV Shade Canopy / Walkway Arcade",
        "where": "Bus stops, traffic-signal waiting islands, and sunlit market pedestrian links.",
        "how": "Mount modular tensile fabric or louvered steel-bamboo pergolas allowing hot air to vent upward.",
        "timeline": "1-3 weeks fabrication/mount; cuts direct radiant heat load on Day 1.",
        "maintenance": "Check anchor bolts pre-monsoon and wash light-colored canopies annually.",
    },
    "mist_kiosk": {
        "title": "Drinking Water & Evaporative Mist Kiosk",
        "where": "Transit exits, hawker belts, and crowded daytime intersections.",
        "how": "Deploy solar/grid chilled-water taps paired with low-flow high-pressure fog nozzles on shaded poles.",
        "timeline": "1-2 weeks modular installation; active during 11:00-17:00 peak stress hours.",
        "maintenance": "Filter/descale nozzles monthly and sanitize drinking-water lines weekly.",
    },
    "cool_shelter": {
        "title": "Ventilated Cool Rest Shelter",
        "where": "High-footfall hubs serving gig workers, daily-wage crews, and seniors.",
        "how": "Build cross-ventilated insulated booth with bench seating, fans/evaporative pad, ORS rack, and drinking water.",
        "timeline": "3-5 weeks modular assembly; highest emergency heatwave readiness.",
        "maintenance": "Daily water refill, ORS restocking, and basic sanitation checks in summer.",
    },
    "native_trees": {
        "title": "Native Multi-Species Canopy Cluster",
        "where": "Low-NDVI open edges, institutional setbacks, and barren road medians.",
        "how": "Mix tall canopy (Peepal, Neem) with mid-height flowering natives (Amaltas, Kachnar) in connected soil pits.",
        "timeline": "2-4 weeks planting; steady NDVI and biomass gain over 5+ years.",
        "maintenance": "Mulch root zones and water regularly through the first two dry seasons.",
    },
    "pocket_meadow": {
        "title": "Native Urban Pocket Meadow",
        "where": "Compacted bare earth triangles, idle municipal lots, and wide roundabouts.",
        "how": "De-compact soil, mix compost, and establish hardy native grasses and low flowering groundcovers.",
        "timeline": "2-3 weeks; green cover surges within 1-2 months of monsoon.",
        "maintenance": "Seasonal selective mowing once a year; avoid harsh chemical weeding.",
    },
    "shrub_buffer": {
        "title": "Roadside Native Shrub Verge Buffer",
        "where": "Narrow medians and footpath curbs too tight for full-size canopy trees.",
        "how": "Plant staggered native shrubs (Hibiscus, Bougainvillea, Nerium, Vetiver) in narrow soil trenches.",
        "timeline": "1-2 weeks; fast establishment and particulate-dust capture.",
        "maintenance": "Trim edges for road sightlines and irrigate twice weekly during summer.",
    },
}


def get_mode_kinds(mode: str) -> List[str]:
    spec = MODE_META.get(mode) or MODE_META["temp"]
    return list(spec["interventions"])  # type: ignore[arg-type]


def is_eligible(cell: Mapping[str, float], kind: str) -> bool:
    """Check whether a cell can physically accept the specified intervention."""
    spec = INTERVENTION_CATALOG.get(kind)
    if spec is None:
        return False
    green = float(cell["green_cover"])
    bldg = float(cell["building_density"])
    return green <= float(spec["max_green"]) and bldg >= float(spec["min_building"])


def compute_temp_drop_c(cell: Mapping[str, float], kind: str) -> float:
    """Expected direct air cooling (deg C); pure drainage/shrubs return honest 0-small values."""
    if kind in ("tree", "cool_roof", "pocket_park"):
        return intervention_cooling_c(cell, kind)
    bldg = float(cell["building_density"])
    imp = float(cell["road_impervious"])
    green = float(cell["green_cover"])

    if kind == "storm_drain":
        return 0.0
    if kind == "bioswale":
        return round(0.18 + 0.18 * imp, 3)
    if kind == "permeable_paving":
        return round(0.22 + 0.25 * imp, 3)
    if kind == "rain_garden":
        return round(0.78 + 0.65 * (1.0 - green) + 0.35 * imp, 3)
    if kind == "tree_bioswale":
        return round(0.52 + 0.48 * (1.0 - green) + 0.28 * imp, 3)
    if kind == "green_roof":
        return round(0.42 + 0.72 * bldg + 0.12 * imp, 3)
    if kind == "shade_canopy":
        return round(0.25 + 0.22 * imp, 3)
    if kind == "mist_kiosk":
        return round(0.35 + 0.15 * imp, 3)
    if kind == "cool_shelter":
        return round(0.42 + 0.18 * imp, 3)
    if kind == "native_trees":
        return round(0.50 + 0.52 * (1.0 - green) + 0.22 * imp, 3)
    if kind == "pocket_meadow":
        return round(0.28 + 0.30 * (1.0 - green), 3)
    if kind == "shrub_buffer":
        return round(0.12 + 0.16 * (1.0 - green), 3)
    return 0.0


def compute_flood_drop_pts(cell: Mapping[str, float], kind: str) -> float:
    """Expected direct monsoon flood-risk score reduction (0-100 pts)."""
    score = float(cell.get("flood_risk_score", 0.0))
    sink = min(1.0, float(cell.get("sink_depth_m", 0.0)) / 3.0)
    imp = float(cell["road_impervious"])
    bldg = float(cell["building_density"])

    if kind == "cool_roof":
        return 0.0  # Scientifically honest: reflective roof coating does not drain stormwater
    if kind == "storm_drain":
        raw = 18.0 + 14.0 * sink + 6.0 * imp
    elif kind == "bioswale":
        raw = 12.0 + 9.0 * sink + 8.0 * imp
    elif kind == "permeable_paving":
        raw = 14.0 + 13.0 * imp
    elif kind == "rain_garden":
        raw = 15.0 + 10.0 * sink + 8.0 * imp
    elif kind == "tree_bioswale":
        raw = 13.0 + 8.0 * sink + 6.0 * imp
    elif kind == "green_roof":
        raw = 7.0 + 12.0 * bldg
    elif kind == "pocket_park":
        raw = 6.0 + 5.0 * imp
    elif kind in ("tree", "native_trees"):
        raw = 3.0 + 2.5 * imp
    elif kind == "pocket_meadow":
        raw = 5.0 + 4.0 * imp
    elif kind == "shrub_buffer":
        raw = 2.5 + 2.0 * imp
    else:
        raw = 0.0
    return round(min(score * 0.65, raw), 2)


def compute_hi_drop_c(cell: Mapping[str, float], kind: str) -> float:
    """Expected localized Heat Index (feels-like deg C) relief for pedestrians."""
    exp = float(cell.get("exposure_weight", 0.5))
    air_drop = compute_temp_drop_c(cell, kind)
    if kind == "shade_canopy":
        return round(1.1 + 0.9 * exp + air_drop * 0.5, 2)
    if kind == "mist_kiosk":
        return round(1.6 + 1.1 * exp + air_drop * 0.6, 2)
    if kind == "cool_shelter":
        return round(2.1 + 1.2 * exp + air_drop * 0.7, 2)
    if kind in ("tree", "native_trees", "tree_bioswale", "pocket_park", "rain_garden"):
        return round(air_drop * 1.15, 2)
    return round(air_drop * 0.75, 2)


def compute_ndvi_gain(cell: Mapping[str, float], kind: str) -> float:
    """Expected local NDVI proxy increase (scaled by remaining non-green room)."""
    room = max(0.05, 1.0 - float(cell["green_cover"]))
    if kind == "native_trees":
        return round(min(0.32, 0.24 * room), 3)
    if kind == "pocket_meadow":
        return round(min(0.28, 0.21 * room), 3)
    if kind == "shrub_buffer":
        return round(min(0.16, 0.12 * room), 3)
    if kind in ("pocket_park", "rain_garden"):
        return round(min(0.28, 0.22 * room), 3)
    if kind in ("tree", "tree_bioswale"):
        return round(min(0.22, 0.17 * room), 3)
    if kind == "bioswale":
        return round(min(0.14, 0.11 * room), 3)
    if kind == "green_roof":
        return round(min(0.18, 0.14 * float(cell["building_density"])), 3)
    return 0.0


def compute_intervention_impacts(cell: Mapping[str, float], kind: str) -> Dict[str, float]:
    """Return full honest multi-hazard impact vector for a single cell + intervention."""
    temp_drop = compute_temp_drop_c(cell, kind)
    flood_drop = compute_flood_drop_pts(cell, kind)
    hi_drop = compute_hi_drop_c(cell, kind)
    ndvi_gain = compute_ndvi_gain(cell, kind)
    # Approximate combined hazard drop (60% heat score drop + 40% flood score drop)
    heat_pts_drop = temp_drop * 10.5
    combined_drop = round(0.60 * heat_pts_drop + 0.40 * flood_drop, 2)
    return {
        "temp_drop_c": round(temp_drop, 2),
        "flood_drop_pts": round(flood_drop, 1),
        "hi_drop_c": round(hi_drop, 2),
        "ndvi_gain": round(ndvi_gain, 3),
        "combined_drop_pts": round(combined_drop, 1),
    }


def flood_category(score: float) -> str:
    if score >= 68.0:
        return "Severe"
    if score >= 52.0:
        return "High"
    if score >= 36.0:
        return "Moderate"
    return "Low"


def combined_category(score: float) -> str:
    if score >= 72.0:
        return "Critical"
    if score >= 55.0:
        return "High"
    if score >= 38.0:
        return "Moderate"
    return "Low"


def build_mode_payload() -> Dict[str, object]:
    """Return UI-friendly metadata for all modes and interventions."""
    return {
        "mode_order": MODE_ORDER,
        "modes": MODE_META,
        "catalog": INTERVENTION_CATALOG,
    }
