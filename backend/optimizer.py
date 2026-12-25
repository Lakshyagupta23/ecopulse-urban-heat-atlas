"""Spatial multi-mode intervention optimizer for EcoPulse.

Implements a greedy marginal-benefit knapsack pass selecting the highest
mode-specific risk reduction per INR under a user budget, including orthogonal
neighbor spillover effects across Heat, Flood, Heat+Flood, Health, and NDVI.
"""

from __future__ import annotations

from typing import Dict, List, Mapping, Sequence, Tuple

from interventions import (
    INTERVENTION_CATALOG,
    MODE_META,
    combined_category,
    compute_flood_drop_pts,
    compute_hi_drop_c,
    compute_intervention_impacts,
    compute_ndvi_gain,
    compute_temp_drop_c,
    flood_category,
    get_mode_kinds,
    is_eligible,
)
from physics_model import compute_heat_index_c, compute_heat_risk_score, risk_category
from roi import compute_5yr_roi

__all__ = [
    "INTERVENTION_CATALOG",
    "is_eligible",
    "apply_interventions_to_temps",
    "optimize_cooling_plan",
]


def _base_ndvi_proxy(cell: Mapping[str, float]) -> float:
    return max(-0.15, min(0.85, 0.78 * float(cell["green_cover"]) - 0.14 * float(cell["road_impervious"]) + 0.05))


def apply_interventions_to_temps(
    cells: Sequence[Mapping[str, float]],
    base_deltas: Mapping[str, float],
    placements: Mapping[str, str],
    ambient_temp_c: float,
    rh_pct: float = 40.0,
) -> Dict[str, Dict[str, object]]:
    """Apply direct + neighbor spillover effects across heat, flood, health, and NDVI."""
    by_rc: Dict[Tuple[int, int], str] = {
        (int(c["row"]), int(c["col"])): str(c["id"]) for c in cells
    }
    by_id: Dict[str, Mapping[str, float]] = {str(c["id"]): c for c in cells}

    cooling: Dict[str, float] = {str(c["id"]): 0.0 for c in cells}
    flood_drop: Dict[str, float] = {str(c["id"]): 0.0 for c in cells}
    hi_drop: Dict[str, float] = {str(c["id"]): 0.0 for c in cells}
    ndvi_gain: Dict[str, float] = {str(c["id"]): 0.0 for c in cells}

    for cell_id, kind in placements.items():
        if kind not in INTERVENTION_CATALOG or cell_id not in by_id:
            continue
        cell = by_id[cell_id]
        spill_ratio = float(INTERVENTION_CATALOG[kind]["spillover"])
        d_temp = compute_temp_drop_c(cell, kind)
        d_flood = compute_flood_drop_pts(cell, kind)
        d_hi = compute_hi_drop_c(cell, kind)
        d_ndvi = compute_ndvi_gain(cell, kind)

        cooling[cell_id] += d_temp
        flood_drop[cell_id] += d_flood
        hi_drop[cell_id] += d_hi
        ndvi_gain[cell_id] += d_ndvi

        r, col = int(cell["row"]), int(cell["col"])
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nid = by_rc.get((r + dr, col + dc))
            if nid is not None:
                cooling[nid] += d_temp * spill_ratio
                flood_drop[nid] += d_flood * spill_ratio
                hi_drop[nid] += d_hi * spill_ratio
                ndvi_gain[nid] += d_ndvi * spill_ratio * 0.5

    updated: Dict[str, Dict[str, object]] = {}
    for cell in cells:
        cid = str(cell["id"])
        cool_drop = min(2.8, cooling[cid])
        new_delta = round(max(-2.2, float(base_deltas[cid]) - cool_drop), 3)
        new_temp = round(ambient_temp_c + new_delta, 2)
        new_risk = compute_heat_risk_score(new_delta, float(cell["exposure_weight"]), ambient_temp_c)

        base_flood = float(cell.get("flood_risk_score", 0.0))
        f_drop = min(base_flood * 0.72, flood_drop[cid])
        new_flood = round(max(0.0, base_flood - f_drop), 1)

        base_hi = float(cell.get("heat_index_c", compute_heat_index_c(ambient_temp_c + float(base_deltas[cid]), rh_pct)))
        h_drop = min(6.5, hi_drop[cid])
        new_hi = round(max(new_temp - 0.5, base_hi - h_drop), 2)

        base_ndvi = float(cell.get("ndvi_proxy", _base_ndvi_proxy(cell)))
        n_gain = min(0.38, ndvi_gain[cid])
        new_ndvi = round(max(-0.15, min(0.88, base_ndvi + n_gain)), 3)

        new_combined = round(max(0.0, min(100.0, 0.60 * new_risk + 0.40 * new_flood)), 1)

        updated[cid] = {
            "cooling_applied_c": round(cool_drop, 3),
            "delta_t_c": new_delta,
            "predicted_temp_c": new_temp,
            "risk_score": new_risk,
            "risk_level": risk_category(ambient_temp_c, new_delta),
            "flood_drop_pts": round(f_drop, 1),
            "flood_risk_score": new_flood,
            "flood_risk_level": flood_category(new_flood),
            "hi_drop_c": round(h_drop, 2),
            "heat_index_c": new_hi,
            "ndvi_gain": round(n_gain, 3),
            "ndvi_proxy": new_ndvi,
            "combined_hazard_score": new_combined,
            "combined_hazard_tier": combined_category(new_combined),
            "intervention": placements.get(cid),
        }
    return updated


def _summarize_grid(
    cells: Sequence[Mapping[str, float]],
    deltas: Mapping[str, float],
    ambient_temp_c: float,
) -> Dict[str, object]:
    temps = [ambient_temp_c + float(deltas[str(c["id"])]) for c in cells]
    ds = [float(deltas[str(c["id"])]) for c in cells]
    high_risk = sum(
        1 for c in cells if risk_category(ambient_temp_c, float(deltas[str(c["id"])])) in ("High", "Extreme")
    )
    weighted_exposure = sum(
        max(0.0, float(deltas[str(c["id"])])) * float(c["exposure_weight"]) for c in cells
    )
    return {
        "peak_temp_c": round(max(temps), 2),
        "mean_temp_c": round(sum(temps) / len(temps), 2),
        "peak_delta_t_c": round(max(ds), 2),
        "mean_delta_t_c": round(sum(ds) / len(ds), 2),
        "high_risk_cells": int(high_risk),
        "weighted_heat_exposure": round(weighted_exposure, 2),
    }


def _candidate_score(
    cell: Mapping[str, float],
    delta: float,
    kind: str,
    mode: str,
    exp_self: float,
    exp_neighbors: float,
) -> Tuple[float, float]:
    """Return (benefit_score, primary_direct_impact) for the active mode."""
    impacts = compute_intervention_impacts(cell, kind)
    spill_ratio = float(INTERVENTION_CATALOG[kind]["spillover"])

    if mode == "flood":
        direct = impacts["flood_drop_pts"]
        sink_mult = 0.7 + 0.6 * min(1.0, float(cell.get("sink_depth_m", 0.0)) / 3.0)
        sev = float(cell.get("flood_risk_score", 0.0)) / 60.0
        benefit = direct * (1.0 + spill_ratio * 2.0) * sink_mult * max(0.3, sev)
        return benefit, direct
    if mode == "combined":
        direct = impacts["combined_drop_pts"]
        sev = float(cell.get("combined_hazard_score", 0.0)) / 60.0
        benefit = direct * (0.65 * exp_self + 0.35 + spill_ratio * 1.4) * max(0.3, sev)
        return benefit, direct
    if mode == "health":
        direct = impacts["hi_drop_c"]
        heat_mult = 0.6 + 0.4 * max(0.0, delta)
        benefit = direct * (0.35 + 1.4 * exp_self + spill_ratio * exp_neighbors * 0.5) * heat_mult
        return benefit, direct
    if mode == "ndvi":
        direct = impacts["ndvi_gain"]
        room = max(0.1, 1.0 - float(cell["green_cover"]))
        benefit = (direct * 100.0) * (0.7 + 0.6 * room) * (1.0 + spill_ratio)
        return benefit, direct

    # Default: "temp" (Heat)
    direct = impacts["temp_drop_c"]
    spill = direct * spill_ratio
    severity_mult = 0.65 + 0.35 * max(0.0, delta)
    benefit = (direct * exp_self + spill * exp_neighbors) * severity_mult
    return benefit, direct


def optimize_cooling_plan(
    cells: Sequence[Mapping[str, float]],
    base_deltas: Mapping[str, float],
    budget_inr: int,
    ambient_temp_c: float,
    existing_placements: Mapping[str, str] | None = None,
    allowed_types: Sequence[str] | None = None,
    balanced_mix: bool = False,
    cost_overrides: Mapping[str, int] | None = None,
    mode: str = "temp",
    rh_pct: float = 40.0,
) -> Dict[str, object]:
    """Select an optimal mode-matched intervention plan under budget_inr."""
    active_mode = mode if mode in MODE_META else "temp"
    default_types = get_mode_kinds(active_mode)
    types = [t for t in (allowed_types or default_types) if t in INTERVENTION_CATALOG]
    if not types:
        types = default_types

    cost_map: Dict[str, int] = {
        k: max(2000, int((cost_overrides or {}).get(k, int(INTERVENTION_CATALOG[k]["cost_inr"]))))
        for k in types
    }
    for k, v in INTERVENTION_CATALOG.items():
        if k not in cost_map:
            cost_map[k] = max(2000, int((cost_overrides or {}).get(k, int(v["cost_inr"]))))
    min_cost = min(cost_map[k] for k in types)

    placements: Dict[str, str] = dict(existing_placements or {})
    spent = sum(cost_map.get(kind, 0) for kind in placements.values() if kind in INTERVENTION_CATALOG)
    remaining_budget = max(0, int(budget_inr) - spent)

    by_rc = {(int(c["row"]), int(c["col"])): str(c["id"]) for c in cells}
    by_id = {str(c["id"]): c for c in cells}

    candidates_by_type: Dict[str, List[Tuple[float, str, str, int, float]]] = {t: [] for t in types}
    all_candidates: List[Tuple[float, str, str, int, float]] = []

    for cell in cells:
        cid = str(cell["id"])
        if cid in placements:
            continue
        delta = float(base_deltas[cid])
        if active_mode == "temp" and delta < 0.20:
            continue
        if active_mode == "flood" and float(cell.get("flood_risk_score", 0.0)) < 18.0:
            continue
        if active_mode == "ndvi" and float(cell["green_cover"]) > 0.72:
            continue

        r, col = int(cell["row"]), int(cell["col"])
        neighbors = [
            by_rc[(r + dr, col + dc)]
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
            if (r + dr, col + dc) in by_rc
        ]
        exp_self = float(cell["exposure_weight"])
        exp_neighbors = sum(float(by_id[n]["exposure_weight"]) for n in neighbors)

        for kind in types:
            if not is_eligible(cell, kind):
                continue
            cost = cost_map[kind]
            benefit, direct = _candidate_score(cell, delta, kind, active_mode, exp_self, exp_neighbors)
            if benefit <= 0.0:
                continue
            efficiency = benefit / (cost / 1000.0)
            entry = (efficiency, cid, kind, cost, direct)
            candidates_by_type[kind].append(entry)
            all_candidates.append(entry)

    for t in types:
        candidates_by_type[t].sort(key=lambda item: item[0], reverse=True)
    all_candidates.sort(key=lambda item: item[0], reverse=True)

    selected_actions: List[Dict[str, object]] = []
    used_cells = set(placements.keys())
    counts: Dict[str, int] = {k: 0 for k in types}

    def _apply_entry(entry: Tuple[float, str, str, int, float]) -> bool:
        nonlocal remaining_budget, spent
        _, cid, kind, cost, direct = entry
        if cid in used_cells or cost > remaining_budget:
            return False
        placements[cid] = kind
        used_cells.add(cid)
        remaining_budget -= cost
        spent += cost
        counts[kind] = counts.get(kind, 0) + 1
        cell_impacts = compute_intervention_impacts(by_id[cid], kind)
        selected_actions.append(
            {
                "cell_id": cid,
                "intervention": kind,
                "label": str(INTERVENTION_CATALOG[kind]["label"]),
                "cost_inr": cost,
                "direct_cooling_c": cell_impacts["temp_drop_c"],
                "primary_metric": str(MODE_META[active_mode]["metric_key"]),
                "primary_value": round(direct, 3),
                "impacts": cell_impacts,
            }
        )
        return True

    # Balanced portfolio pass: allocate realistic shares across the 3 mode-matched actions
    if balanced_mix and remaining_budget >= 65000 and len(types) >= 3:
        cap_high = int(remaining_budget * 0.28)
        spent_high = 0
        for entry in candidates_by_type.get(types[2], []):
            if spent_high + entry[3] > cap_high:
                continue
            if _apply_entry(entry):
                spent_high += entry[3]

        cap_mid = int(budget_inr * 0.30)
        spent_mid = 0
        for entry in candidates_by_type.get(types[1], []):
            if spent_mid + entry[3] > cap_mid:
                continue
            if _apply_entry(entry):
                spent_mid += entry[3]

    # Fill remaining budget greedily by highest impact-per-rupee
    for entry in all_candidates:
        if remaining_budget < min_cost:
            break
        _apply_entry(entry)

    updated = apply_interventions_to_temps(cells, base_deltas, placements, ambient_temp_c, rh_pct=rh_pct)
    after_deltas = {cid: float(info["delta_t_c"]) for cid, info in updated.items()}

    before = _summarize_grid(cells, base_deltas, ambient_temp_c)
    after = _summarize_grid(cells, after_deltas, ambient_temp_c)

    base_exp = float(before["weighted_heat_exposure"]) or 1.0
    after_exp = float(after["weighted_heat_exposure"])
    exposure_cut_pct = round(max(0.0, (base_exp - after_exp) / base_exp * 100.0), 1)

    n_cells = max(1, len(cells))
    flood_base_high = sum(1 for c in cells if float(c.get("flood_risk_score", 0.0)) >= 52.0)
    flood_after_high = sum(1 for info in updated.values() if float(info["flood_risk_score"]) >= 52.0)
    flood_drop_avg = round(sum(float(info["flood_drop_pts"]) for info in updated.values()) / n_cells, 2)
    hi_drop_avg = round(sum(float(info["hi_drop_c"]) for info in updated.values()) / n_cells, 2)
    ndvi_gain_avg = round(sum(float(info["ndvi_gain"]) for info in updated.values()) / n_cells, 3)

    base_comb = sum(
        0.60 * compute_heat_risk_score(float(base_deltas[str(c["id"])]), float(c["exposure_weight"]), ambient_temp_c)
        + 0.40 * float(c.get("flood_risk_score", 0.0))
        for c in cells
    ) / n_cells
    after_comb = sum(float(info["combined_hazard_score"]) for info in updated.values()) / n_cells
    comb_drop_avg = round(max(0.0, base_comb - after_comb), 2)

    return {
        "mode": active_mode,
        "budget_inr": int(budget_inr),
        "spent_inr": int(spent),
        "remaining_inr": int(remaining_budget),
        "counts": counts,
        "placements": placements,
        "actions": selected_actions,
        "before": before,
        "after": after,
        "impact": {
            "peak_temp_drop_c": round(float(before["peak_temp_c"]) - float(after["peak_temp_c"]), 2),
            "mean_temp_drop_c": round(float(before["mean_temp_c"]) - float(after["mean_temp_c"]), 2),
            "high_risk_cells_reduced": int(before["high_risk_cells"]) - int(after["high_risk_cells"]),
            "exposure_reduction_pct": exposure_cut_pct,
            "flood_risk_drop_avg": flood_drop_avg,
            "flood_high_reduced": flood_base_high - flood_after_high,
            "mean_hi_drop_c": hi_drop_avg,
            "mean_ndvi_gain": ndvi_gain_avg,
            "combined_drop_avg": comb_drop_avg,
        },
        "costs_used": {k: cost_map[k] for k in types},
        "roi_5yr": compute_5yr_roi(counts, int(spent)),
        "cells_after": updated,
    }
