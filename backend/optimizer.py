"""Spatial cooling intervention optimizer for EcoPulse.

Implements a greedy marginal-benefit knapsack pass selecting the highest
cooling-reduction * exposure-weight per INR under a user budget, including
realistic orthogonal neighbor spillover effects.
"""

from __future__ import annotations

from typing import Dict, List, Mapping, Sequence, Tuple

from physics_model import compute_heat_risk_score, intervention_cooling_c, risk_category
from roi import compute_5yr_roi

INTERVENTION_CATALOG: Dict[str, Dict[str, object]] = {
    "tree": {
        "label": "Street Trees",
        "cost_inr": 12000,
        "spillover": 0.22,
        "max_green": 0.85,
        "min_building": 0.0,
        "description": "Shade canopy cluster (~10 mature-equivalent trees) cooling asphalt and pedestrians.",
    },
    "cool_roof": {
        "label": "Cool Roof",
        "cost_inr": 18000,
        "spillover": 0.08,
        "max_green": 1.0,
        "min_building": 0.14,
        "description": "High-albedo reflective roof coating cutting solar absorption on dense blocks.",
    },
    "pocket_park": {
        "label": "Pocket Park",
        "cost_inr": 35000,
        "spillover": 0.28,
        "max_green": 0.70,
        "min_building": 0.0,
        "description": "De-paved shaded mini-plaza with permeable surfaces and dense vegetation.",
    },
}


def is_eligible(cell: Mapping[str, float], kind: str) -> bool:
    """Check whether a cell can physically accept an intervention type."""
    spec = INTERVENTION_CATALOG[kind]
    green = float(cell["green_cover"])
    bldg = float(cell["building_density"])
    return green <= float(spec["max_green"]) and bldg >= float(spec["min_building"])


def apply_interventions_to_temps(
    cells: Sequence[Mapping[str, float]],
    base_deltas: Mapping[str, float],
    placements: Mapping[str, str],
    ambient_temp_c: float,
) -> Dict[str, Dict[str, object]]:
    """Apply direct + neighbor spillover cooling for all placed interventions."""
    by_rc: Dict[Tuple[int, int], str] = {
        (int(c["row"]), int(c["col"])): str(c["id"]) for c in cells
    }
    by_id: Dict[str, Mapping[str, float]] = {str(c["id"]): c for c in cells}

    cooling: Dict[str, float] = {str(c["id"]): 0.0 for c in cells}

    for cell_id, kind in placements.items():
        if kind not in INTERVENTION_CATALOG or cell_id not in by_id:
            continue
        cell = by_id[cell_id]
        direct = intervention_cooling_c(cell, kind)
        spill = direct * float(INTERVENTION_CATALOG[kind]["spillover"])
        cooling[cell_id] += direct

        r, c = int(cell["row"]), int(cell["col"])
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nid = by_rc.get((r + dr, c + dc))
            if nid is not None:
                cooling[nid] += spill

    updated: Dict[str, Dict[str, object]] = {}
    for cell in cells:
        cid = str(cell["id"])
        cool_drop = min(2.8, cooling[cid])  # Physical diminishing-returns cap
        new_delta = round(max(-2.2, float(base_deltas[cid]) - cool_drop), 3)
        new_temp = round(ambient_temp_c + new_delta, 2)
        new_risk = compute_heat_risk_score(new_delta, float(cell["exposure_weight"]), ambient_temp_c)
        updated[cid] = {
            "cooling_applied_c": round(cool_drop, 3),
            "delta_t_c": new_delta,
            "predicted_temp_c": new_temp,
            "risk_score": new_risk,
            "risk_level": risk_category(ambient_temp_c, new_delta),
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


def optimize_cooling_plan(
    cells: Sequence[Mapping[str, float]],
    base_deltas: Mapping[str, float],
    budget_inr: int,
    ambient_temp_c: float,
    existing_placements: Mapping[str, str] | None = None,
    allowed_types: Sequence[str] | None = None,
    balanced_mix: bool = False,
    cost_overrides: Mapping[str, int] | None = None,
) -> Dict[str, object]:
    """Select an optimal intervention plan under budget_inr using greedy gain/cost.

    When balanced_mix=True, reserves reasonable shares across Pocket Parks,
    Cool Roofs (on dense buildings), and Street Trees so planners get a
    realistic multi-strategy urban cooling portfolio.
    """
    cost_map: Dict[str, int] = {
        k: max(2000, int((cost_overrides or {}).get(k, int(v["cost_inr"]))))
        for k, v in INTERVENTION_CATALOG.items()
    }
    min_cost = min(cost_map.values())
    types = [t for t in (allowed_types or ["tree", "cool_roof", "pocket_park"]) if t in INTERVENTION_CATALOG]
    placements: Dict[str, str] = dict(existing_placements or {})
    spent = 0
    for cid, kind in placements.items():
        if kind in cost_map:
            spent += cost_map[kind]

    remaining_budget = max(0, int(budget_inr) - spent)
    by_rc = {(int(c["row"]), int(c["col"])): str(c["id"]) for c in cells}
    by_id = {str(c["id"]): c for c in cells}

    # Pre-score candidates per intervention type prioritizing hotter, high-exposure cells
    candidates_by_type: Dict[str, List[Tuple[float, str, str, int, float]]] = {t: [] for t in types}
    all_candidates: List[Tuple[float, str, str, int, float]] = []

    for cell in cells:
        cid = str(cell["id"])
        if cid in placements:
            continue
        delta = float(base_deltas[cid])
        if delta < 0.20:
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
            spec = INTERVENTION_CATALOG[kind]
            cost = cost_map[kind]
            direct = intervention_cooling_c(cell, kind)
            spill = direct * float(spec["spillover"])
            severity_mult = 0.65 + 0.35 * max(0.0, delta)
            benefit = (direct * exp_self + spill * exp_neighbors) * severity_mult
            efficiency = benefit / (cost / 1000.0)
            entry = (efficiency, cid, kind, cost, direct)
            candidates_by_type[kind].append(entry)
            all_candidates.append(entry)

    for t in types:
        candidates_by_type[t].sort(key=lambda item: item[0], reverse=True)
    all_candidates.sort(key=lambda item: item[0], reverse=True)

    selected_actions: List[Dict[str, object]] = []
    used_cells = set(placements.keys())
    counts: Dict[str, int] = {k: 0 for k in INTERVENTION_CATALOG}

    def _apply_entry(entry: Tuple[float, str, str, int, float]) -> bool:
        nonlocal remaining_budget, spent
        _, cid, kind, cost, direct = entry
        if cid in used_cells or cost > remaining_budget:
            return False
        placements[cid] = kind
        used_cells.add(cid)
        remaining_budget -= cost
        spent += cost
        counts[kind] += 1
        selected_actions.append(
            {
                "cell_id": cid,
                "intervention": kind,
                "label": str(INTERVENTION_CATALOG[kind]["label"]),
                "cost_inr": cost,
                "direct_cooling_c": direct,
            }
        )
        return True

    # Balanced portfolio pass: allocate ~24% pocket parks, ~28% cool roofs, rest trees
    if balanced_mix and remaining_budget >= 65000:
        park_cap = int(remaining_budget * 0.24)
        park_spent = 0
        for entry in candidates_by_type.get("pocket_park", []):
            if park_spent + entry[3] > park_cap:
                continue
            if _apply_entry(entry):
                park_spent += entry[3]

        roof_cap = int(budget_inr * 0.28)
        roof_spent = 0
        for entry in candidates_by_type.get("cool_roof", []):
            if roof_spent + entry[3] > roof_cap:
                continue
            if _apply_entry(entry):
                roof_spent += entry[3]

    # Fill remaining budget greedily by highest cooling-per-rupee
    for entry in all_candidates:
        if remaining_budget < min_cost:
            break
        _apply_entry(entry)

    updated = apply_interventions_to_temps(cells, base_deltas, placements, ambient_temp_c)
    after_deltas = {cid: float(info["delta_t_c"]) for cid, info in updated.items()}

    before = _summarize_grid(cells, base_deltas, ambient_temp_c)
    after = _summarize_grid(cells, after_deltas, ambient_temp_c)

    base_exp = float(before["weighted_heat_exposure"]) or 1.0
    after_exp = float(after["weighted_heat_exposure"])
    exposure_cut_pct = round(max(0.0, (base_exp - after_exp) / base_exp * 100.0), 1)

    return {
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
        },
        "costs_used": cost_map,
        "roi_5yr": compute_5yr_roi(counts, int(spent)),
        "cells_after": updated,
    }
