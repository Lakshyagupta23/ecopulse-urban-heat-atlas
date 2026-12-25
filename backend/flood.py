"""Monsoon flash-flood & waterlogging risk proxy using real 90m DEM & rainfall intensity."""

from __future__ import annotations

from typing import Dict, List, Mapping, Sequence, Tuple


def compute_flood_scores(
    cells: Sequence[Mapping[str, float]],
    rainfall_mm_hr: float = 50.0,
) -> Dict[str, Dict[str, object]]:
    """Estimate localized waterlogging risk from real elevation, runoff & rain rate.

    Uses a transparent Topographic Depression + Runoff + Cloudburst scaling proxy:
    - Local sink depth: how far a cell sits below its surrounding 5x5 elevation mean.
    - Impervious runoff factor: asphalt/buildings prevent stormwater percolation.
    - Green/park drainage credit: permeable vegetation absorbs rainfall.
    - Rainfall intensity multiplier: scales risk smoothly from 20 mm/hr (light shower)
      through 50 mm/hr (heavy Delhi monsoon) to 150 mm/hr (extreme cloudburst).
    """
    rain = max(10.0, min(200.0, float(rainfall_mm_hr)))
    rain_factor = 0.60 + 0.40 * (rain / 50.0)

    by_rc: Dict[Tuple[int, int], float] = {
        (int(c["row"]), int(c["col"])): float(c["elevation_m"]) for c in cells
    }
    elevs = [float(c["elevation_m"]) for c in cells]
    mean_elev = sum(elevs) / max(1, len(elevs))
    min_elev = min(elevs)
    elev_span = max(1.0, max(elevs) - min_elev)

    results: Dict[str, Dict[str, object]] = {}
    for c in cells:
        cid = str(c["id"])
        r, col = int(c["row"]), int(c["col"])
        elev = float(c["elevation_m"])

        neigh: List[float] = []
        for dr in range(-2, 3):
            for dc in range(-2, 3):
                if (r + dr, col + dc) in by_rc:
                    neigh.append(by_rc[(r + dr, col + dc)])
        local_mean = sum(neigh) / max(1, len(neigh))
        sink_depth_m = max(0.0, local_mean - elev)
        global_low = 1.0 - max(0.0, min(1.0, (elev - min_elev) / elev_span))

        imp = float(c["road_impervious"])
        green = float(c["green_cover"])
        runoff = max(0.05, min(1.0, 0.85 * imp - 0.55 * green + 0.15))

        raw_score = 100.0 * (
            0.38 * min(1.0, sink_depth_m / 3.5)
            + 0.24 * global_low
            + 0.38 * runoff
        ) * rain_factor
        if elev > mean_elev + 4.0:
            raw_score *= 0.84
        score = round(max(0.0, min(100.0, raw_score)), 1)

        if score >= 68.0:
            level = "Severe"
        elif score >= 52.0:
            level = "High"
        elif score >= 36.0:
            level = "Moderate"
        else:
            level = "Low"

        results[cid] = {
            "flood_risk_score": score,
            "flood_risk_level": level,
            "sink_depth_m": round(sink_depth_m, 2),
            "runoff_pct": round(min(100.0, runoff * 100.0 * (0.75 + 0.25 * (rain / 50.0))), 0),
        }
    return results


def compute_combined_hazard(heat_score: float, flood_score: float) -> Dict[str, object]:
    """Blend heat-risk (60%) and monsoon flood-risk (40%) into year-round hazard score."""
    combined = round(max(0.0, min(100.0, 0.60 * heat_score + 0.40 * flood_score)), 1)
    if combined >= 72.0:
        tier = "Critical"
    elif combined >= 55.0:
        tier = "High"
    elif combined >= 38.0:
        tier = "Moderate"
    else:
        tier = "Low"
    return {"combined_hazard_score": combined, "combined_hazard_tier": tier}
