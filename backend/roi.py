"""5-year cooling ROI, AC energy savings, and carbon sequestration estimator.

Note: Transparent engineering estimates using conservative Delhi commercial
benchmarks (tariff INR 8/kWh, mature street tree ~21 kg CO2/yr ramping up
over 5 years, ~18-32% cooling-load elasticity per degree C of local peak drop).
"""

from __future__ import annotations

from typing import Dict, List, Mapping


TARIFF_INR_PER_KWH = 8.0
CO2_KG_PER_TREE_MATURE = 21.0
CO2_KG_PER_PARK_MATURE = 165.0

# Maturity curve fraction for vegetation cooling & carbon over Years 1..5
TREE_MATURITY = [0.35, 0.55, 0.72, 0.88, 1.00]
ROOF_PERSISTENCE = [1.00, 0.96, 0.93, 0.90, 0.87]


def compute_5yr_roi(counts: Mapping[str, int], spent_inr: int) -> Dict[str, object]:
    """Return year-by-year and 5-year cumulative energy, INR, and CO2 estimates."""
    n_trees = int(counts.get("tree", 0))
    n_roofs = int(counts.get("cool_roof", 0))
    n_parks = int(counts.get("pocket_park", 0))

    # Annual cooling-electricity savings (kWh/yr per mature unit, Delhi May-Sep AC peak)
    kwh_per_tree = 620.0
    kwh_per_roof = 2150.0
    kwh_per_park = 2800.0

    # Grid emission factor (India CEA avg ~0.71 kg CO2 / kWh avoided AC load)
    grid_ef = 0.71

    yearly: List[Dict[str, float | int]] = []
    cum_inr = 0.0
    cum_kwh = 0.0
    cum_co2_kg = 0.0

    for yr in range(5):
        tm = TREE_MATURITY[yr]
        rm = ROOF_PERSISTENCE[yr]
        kwh = n_trees * kwh_per_tree * tm + n_roofs * kwh_per_roof * rm + n_parks * kwh_per_park * (0.55 + 0.45 * tm)
        inr_saved = kwh * TARIFF_INR_PER_KWH
        bio_co2 = (n_trees * 10 * 0.25 * CO2_KG_PER_TREE_MATURE + n_parks * CO2_KG_PER_PARK_MATURE) * tm
        avoided_co2 = kwh * grid_ef
        total_co2 = bio_co2 + avoided_co2

        cum_kwh += kwh
        cum_inr += inr_saved
        cum_co2_kg += total_co2

        yearly.append(
            {
                "year": yr + 1,
                "kwh_saved": round(kwh, 0),
                "inr_saved": round(inr_saved, 0),
                "co2_kg": round(total_co2, 0),
                "cumulative_inr": round(cum_inr, 0),
            }
        )

    payback_years = round(spent_inr / (cum_inr / 5.0), 1) if cum_inr > 0 and spent_inr > 0 else 0.0
    return {
        "tariff_inr_per_kwh": TARIFF_INR_PER_KWH,
        "spent_inr": int(spent_inr),
        "total_5yr_kwh_saved": round(cum_kwh, 0),
        "total_5yr_inr_saved": round(cum_inr, 0),
        "total_5yr_co2_tonnes": round(cum_co2_kg / 1000.0, 2),
        "estimated_payback_years": payback_years,
        "yearly": yearly,
        "note": (
            "Engineering estimate using Delhi commercial tariff (INR 8/kWh), "
            "India CEA grid factor (0.71 kg CO2/kWh), and 5-year tree-canopy maturity ramp."
        ),
    }


def compute_heat_health_advisory(temp_c: float, heat_index_c: float) -> Dict[str, object]:
    """Return actionable heat-health guidance for vulnerable groups."""
    hi = max(temp_c, heat_index_c)
    if hi >= 48.0:
        tier = "Emergency"
        workers = "Halt heavy outdoor work 11:00-16:00; 250 ml ORS every 20 min; mandatory shade."
        seniors = "Stay indoors with cross-ventilation/cooling; avoid all midday trips."
        commute = "Reschedule walks/school transit; use shaded corridors or Metro links."
        hydration_ml_hr = 750
        rest_min_hr = 25
    elif hi >= 41.0:
        tier = "Danger"
        workers = "15-20 min shaded rest per hour; 250 ml water every 25 min."
        seniors = "Limit outdoor errands before 10:00 or after 17:30."
        commute = "Prefer Cool-Walk route; carry cap, umbrella, and water bottle."
        hydration_ml_hr = 600
        rest_min_hr = 15
    elif hi >= 33.0:
        tier = "Caution"
        workers = "10 min shade break per hour during peak sun (12:00-15:00)."
        seniors = "Stay hydrated; take shaded footpaths along parks and arcades."
        commute = "Light breathable clothing; drink water every 45 minutes."
        hydration_ml_hr = 400
        rest_min_hr = 10
    else:
        tier = "Safe"
        workers = "Normal outdoor activity; routine hydration recommended."
        seniors = "Comfortable conditions for walking and park visits."
        commute = "Safe ambient conditions across Connaught Place."
        hydration_ml_hr = 250
        rest_min_hr = 0

    return {
        "tier": tier,
        "heat_index_c": round(hi, 1),
        "hydration_ml_hr": hydration_ml_hr,
        "rest_min_hr": rest_min_hr,
        "groups": {
            "outdoor_workers": workers,
            "seniors": seniors,
            "commuters": commute,
        },
    }
