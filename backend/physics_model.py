"""Physics-informed Urban Heat-Island (UHI) proxy model for Connaught Place.

Computes defensible micro-grid air/surface heat anomaly (delta_t_c) and
apparent heat risk using real OpenStreetMap land morphology combined with
real Open-Meteo meteorology and literature-grounded coefficients:
- Impervious surfaces and buildings store solar energy (albedo/heat capacity).
- Vegetation/green cover provides evapotranspiration and shading cooling.
- Water bodies offer localized evaporative cooling with exponential decay.
- Wind speed flushes trapped urban canyon heat (inverse flushing curve).
- Terrain elevation applies standard environmental lapse rate (-0.0065 C/m).
- +3h thermal lag reflects delayed release from concrete/asphalt mass.

Note: In production, municipal IoT sensor networks or Landsat-9/Sentinel-2 LST
observations replace these proxy target labels with zero API changes.
"""

from __future__ import annotations

import math
from typing import Dict, Mapping


BASE_ELEVATION_M = 216.0


def compute_heat_index_c(temp_c: float, rh_pct: float) -> float:
    """Compute simplified Heat Index (deg C) using Rothfusz regression when hot."""
    rh = max(5.0, min(100.0, rh_pct))
    if temp_c < 26.7:
        # Apparent comfort approximation for cooler winter afternoons
        return round(temp_c + 0.015 * (rh - 50.0), 2)

    t_f = temp_c * 9.0 / 5.0 + 32.0
    hi_f = (
        -42.379
        + 2.04901523 * t_f
        + 10.14333127 * rh
        - 0.22475541 * t_f * rh
        - 0.00683783 * t_f * t_f
        - 0.05481717 * rh * rh
        + 0.00122874 * t_f * t_f * rh
        + 0.00085282 * t_f * rh * rh
        - 0.00000199 * t_f * t_f * rh * rh
    )
    if rh < 13.0 and 80.0 <= t_f <= 112.0:
        hi_f -= ((13.0 - rh) / 4.0) * math.sqrt((17.0 - abs(t_f - 95.0)) / 17.0)
    elif rh > 85.0 and 80.0 <= t_f <= 87.0:
        hi_f += ((rh - 85.0) / 10.0) * ((87.0 - t_f) / 5.0)

    hi_c = (hi_f - 32.0) * 5.0 / 9.0
    return round(hi_c, 2)


def compute_uhi_delta_c(
    cell: Mapping[str, float],
    temp_c: float,
    rh_pct: float,
    wind_kmh: float,
    solar_wm2: float,
    hour_local: float,
    prev_solar_wm2: float | None = None,
) -> float:
    """Compute micro-grid UHI temperature anomaly (deg C) relative to city baseline."""
    bldg = float(cell["building_density"])
    imp = float(cell["road_impervious"])
    green = float(cell["green_cover"])
    water = float(cell["water_proximity"])
    elev = float(cell["elevation_m"])
    canyon = float(cell["central_canyon_index"])

    solar_norm = max(0.0, min(1.15, solar_wm2 / 850.0))
    lag_solar = solar_wm2 if prev_solar_wm2 is None else prev_solar_wm2
    lag_norm = max(0.0, min(1.15, lag_solar / 850.0))

    # Diurnal thermal release factor: peaks late afternoon & early night (15:00 - 22:00)
    hour_rad = ((hour_local - 17.0) / 24.0) * 2.0 * math.pi
    storage_release = 0.55 + 0.45 * math.cos(hour_rad)

    # Low wind traps urban heat; strong wind mixes canopy air
    wind_mps = max(0.3, wind_kmh / 3.6)
    flushing_factor = 1.0 / (1.0 + 0.14 * (wind_mps - 1.0))
    flushing_factor = max(0.55, min(1.25, flushing_factor))

    # Heat gains from built mass, impervious roads, and radial urban canyon trapping
    daytime_heat = (1.65 * imp + 1.35 * bldg + 0.90 * canyon) * (0.45 * solar_norm + 0.55 * lag_norm)
    stored_heat = (0.85 * bldg + 0.65 * imp + 0.55 * canyon) * storage_release

    # Humidity slightly suppresses radiative cooling at night
    humidity_retention = 0.18 * (max(0.0, rh_pct - 40.0) / 60.0) * (bldg + 0.5 * imp)

    # Cooling sinks: evapotranspiration/shading from greenery + water proximity
    veg_cooling = (1.55 + 1.15 * solar_norm) * (green ** 0.85)
    water_cooling = (0.45 + 0.35 * solar_norm) * water

    # Environmental lapse rate relative to CP average elevation
    elev_term = -0.0065 * (elev - BASE_ELEVATION_M)

    # Ambient intensity scaling: UHI intensifies slightly during extreme summer heat
    heat_amp = 1.0 + 0.12 * max(0.0, (temp_c - 30.0) / 13.0)

    raw_delta = (daytime_heat + stored_heat + humidity_retention - veg_cooling - water_cooling) * flushing_factor * heat_amp + elev_term
    return round(max(-1.8, min(6.2, raw_delta)), 3)


def risk_category(temp_c: float, delta_t_c: float) -> str:
    """Classify thermal severity distinguishing true heat traps from shaded parks."""
    eff_t = temp_c + delta_t_c
    if (temp_c >= 39.0 and delta_t_c >= 2.0) or eff_t >= 45.2:
        return "Extreme"
    if (temp_c >= 35.0 and delta_t_c >= 1.0) or delta_t_c >= 2.3 or eff_t >= 43.8:
        return "High"
    if temp_c >= 33.0 or delta_t_c >= 1.1:
        return "Moderate"
    if delta_t_c >= 0.45:
        return "Mild"
    return "Cool"


def compute_heat_risk_score(delta_t_c: float, exposure_weight: float, ambient_temp_c: float) -> float:
    """Normalized 0-100 cell risk score combining thermal spike and footfall exposure."""
    anomaly_part = max(0.0, min(1.0, (delta_t_c + 1.0) / 5.5))
    ambient_part = max(0.0, min(1.0, (ambient_temp_c - 16.0) / 29.0))
    score = 100.0 * (0.58 * anomaly_part + 0.27 * ambient_part + 0.15 * exposure_weight)
    return round(max(0.0, min(100.0, score)), 1)


def intervention_cooling_c(cell: Mapping[str, float], kind: str) -> float:
    """Expected direct local cooling (deg C) for a cooling intervention in a cell."""
    bldg = float(cell["building_density"])
    imp = float(cell["road_impervious"])
    green = float(cell["green_cover"])

    if kind == "tree":
        return round(0.45 + 0.55 * (1.0 - green) + 0.25 * imp, 3)
    if kind == "cool_roof":
        return round(0.35 + 0.85 * bldg + 0.15 * imp, 3)
    if kind == "pocket_park":
        return round(0.85 + 0.75 * (1.0 - green) + 0.45 * imp, 3)
    raise ValueError(f"Unknown intervention kind: {kind}")


def build_feature_row(
    cell: Mapping[str, float],
    temp_c: float,
    rh_pct: float,
    wind_kmh: float,
    solar_wm2: float,
    hour_local: float,
    prev_solar_wm2: float,
) -> Dict[str, float]:
    """Build exact feature vector dict consumed by ML training & inference."""
    hour_rad = (hour_local / 24.0) * 2.0 * math.pi
    return {
        "building_density": float(cell["building_density"]),
        "road_impervious": float(cell["road_impervious"]),
        "green_cover": float(cell["green_cover"]),
        "water_proximity": float(cell["water_proximity"]),
        "elevation_m": float(cell["elevation_m"]),
        "central_canyon_index": float(cell["central_canyon_index"]),
        "ambient_temp_c": float(temp_c),
        "relative_humidity_pct": float(rh_pct),
        "wind_speed_kmh": float(wind_kmh),
        "solar_radiation_wm2": float(solar_wm2),
        "prev_solar_radiation_wm2": float(prev_solar_wm2),
        "hour_sin": round(math.sin(hour_rad), 5),
        "hour_cos": round(math.cos(hour_rad), 5),
    }


FEATURE_COLUMNS = [
    "building_density",
    "road_impervious",
    "green_cover",
    "water_proximity",
    "elevation_m",
    "central_canyon_index",
    "ambient_temp_c",
    "relative_humidity_pct",
    "wind_speed_kmh",
    "solar_radiation_wm2",
    "prev_solar_radiation_wm2",
    "hour_sin",
    "hour_cos",
]
