"""Multi-objective mode-aware Pareto frontier generator."""

from __future__ import annotations

from typing import Dict, List, Mapping, Sequence, Tuple

from interventions import INTERVENTION_CATALOG, MODE_META, get_mode_kinds, is_eligible
from optimizer import _candidate_score, apply_interventions_to_temps


def generate_pareto_frontier(
    cells: Sequence[Mapping[str, float]],
    base_deltas: Mapping[str, float],
    max_budget_inr: int,
    ambient_temp_c: float,
    cost_overrides: Mapping[str, int] | None = None,
    mode: str = "temp",
    rh_pct: float = 40.0,
) -> Dict[str, object]:
    """Generate non-dominated plans across budget & equity weights for the active mode."""
    active_mode = mode if mode in MODE_META else "temp"
    types = get_mode_kinds(active_mode)
    cost_map: Dict[str, int] = {
        k: max(
            int(INTERVENTION_CATALOG[k].get("min_cost_inr", 5000)),
            int((cost_overrides or {}).get(k, int(INTERVENTION_CATALOG[k]["cost_inr"]))),
        )
        for k in types
    }
    by_rc = {(int(c["row"]), int(c["col"])): str(c["id"]) for c in cells}
    by_id = {str(c["id"]): c for c in cells}
    base_exp = sum(max(0.0, float(base_deltas[str(c["id"])])) * float(c["exposure_weight"]) for c in cells) or 1.0
    n_cells = max(1, len(cells))

    configs: List[Tuple[float, float, str]] = [
        (0.20, 0.0, "Starter Eco"),
        (0.35, 0.2, "Low Cost"),
        (0.50, 0.0, "Mid Cost-Optimal"),
        (0.50, 0.8, "Mid Equity-First"),
        (0.70, 0.3, "Balanced Growth"),
        (0.70, 1.0, "High Equity"),
        (0.85, 0.2, "Heavy Action"),
        (1.00, 0.0, "Max Impact / ₹"),
        (1.00, 0.5, "Full Balanced"),
        (1.00, 1.0, "Max Pedestrian Equity"),
    ]

    metric_key = "exposure_reduction_pct"
    if active_mode == "flood":
        metric_key = "flood_risk_drop_avg"
    elif active_mode == "combined":
        metric_key = "combined_drop_avg"
    elif active_mode == "health":
        metric_key = "mean_hi_drop_c"
    elif active_mode == "ndvi":
        metric_key = "mean_ndvi_gain"

    all_points: List[Dict[str, object]] = []
    for idx, (b_frac, eq_w, label) in enumerate(configs):
        b_cap = max(min(cost_map.values()), int(max_budget_inr * b_frac))
        cands: List[Tuple[float, str, str, int]] = []
        for cell in cells:
            cid = str(cell["id"])
            delta = float(base_deltas[cid])
            if active_mode == "temp" and delta < 0.20:
                continue
            if active_mode == "flood" and float(cell.get("flood_risk_score", 0.0)) < 18.0:
                continue
            if active_mode == "ndvi" and float(cell["green_cover"]) > 0.72:
                continue
            r, col = int(cell["row"]), int(cell["col"])
            n_exp = sum(
                float(by_id[by_rc[(r + dr, col + dc)]]["exposure_weight"])
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
                if (r + dr, col + dc) in by_rc
            )
            exp_self = float(cell["exposure_weight"])
            equity_boost = 1.0 + eq_w * (exp_self * 2.2)

            for kind in types:
                if not is_eligible(cell, kind):
                    continue
                benefit, _ = _candidate_score(cell, delta, kind, active_mode, exp_self, n_exp)
                if benefit <= 0.0:
                    continue
                cost = cost_map[kind]
                cands.append(((benefit * equity_boost) / (cost / 1000.0), cid, kind, cost))

        cands.sort(key=lambda x: x[0], reverse=True)
        rem = b_cap
        spent = 0
        used = set()
        placements: Dict[str, str] = {}
        counts = {k: 0 for k in types}

        if "Balanced" in label and rem >= 70000 and len(types) >= 3:
            high_cap = int(rem * 0.24)
            h_spent = 0
            for _, cid, kind, cost in cands:
                if kind == types[2] and cid not in used and h_spent + cost <= high_cap and cost <= rem:
                    placements[cid] = kind
                    used.add(cid)
                    rem -= cost
                    spent += cost
                    h_spent += cost
                    counts[kind] += 1

        for _, cid, kind, cost in cands:
            if cid in used or cost > rem:
                continue
            placements[cid] = kind
            used.add(cid)
            rem -= cost
            spent += cost
            counts[kind] += 1

        updated = apply_interventions_to_temps(cells, base_deltas, placements, ambient_temp_c, rh_pct=rh_pct)
        base_temps = [ambient_temp_c + float(base_deltas[str(c["id"])]) for c in cells]
        new_temps = [float(updated[str(c["id"])]["predicted_temp_c"]) for c in cells]
        mean_drop = round(sum(base_temps) / n_cells - sum(new_temps) / n_cells, 3)
        peak_drop = round(max(base_temps) - max(new_temps), 3)
        after_exp = sum(max(0.0, float(updated[str(c["id"])]["delta_t_c"])) * float(c["exposure_weight"]) for c in cells)
        exp_cut = round(max(0.0, (base_exp - after_exp) / base_exp * 100.0), 2)
        flood_drop_avg = round(sum(float(v["flood_drop_pts"]) for v in updated.values()) / n_cells, 2)
        hi_drop_avg = round(sum(float(v["hi_drop_c"]) for v in updated.values()) / n_cells, 2)
        ndvi_gain_avg = round(sum(float(v["ndvi_gain"]) for v in updated.values()) / n_cells, 3)
        base_comb = sum(float(c.get("combined_hazard_score", 0.0)) for c in cells) / n_cells
        after_comb = sum(float(v["combined_hazard_score"]) for v in updated.values()) / n_cells
        comb_drop_avg = round(max(0.0, base_comb - after_comb), 2)

        pt: Dict[str, object] = {
            "id": f"p{idx}",
            "label": label,
            "spent_inr": spent,
            "equity_weight": eq_w,
            "mean_temp_drop_c": mean_drop,
            "peak_temp_drop_c": peak_drop,
            "exposure_reduction_pct": exp_cut,
            "flood_risk_drop_avg": flood_drop_avg,
            "mean_hi_drop_c": hi_drop_avg,
            "mean_ndvi_gain": ndvi_gain_avg,
            "combined_drop_avg": comb_drop_avg,
            "counts": counts,
            "placements": placements,
            "efficiency_per_lakh": round(exp_cut / max(0.1, spent / 100000.0), 2),
        }
        pt["objective_value"] = float(pt[metric_key])
        all_points.append(pt)

    for p in all_points:
        dominated = any(
            q is not p
            and int(q["spent_inr"]) <= int(p["spent_inr"])
            and float(q["objective_value"]) >= float(p["objective_value"])
            and (
                int(q["spent_inr"]) < int(p["spent_inr"])
                or float(q["objective_value"]) > float(p["objective_value"])
            )
            for q in all_points
        )
        p["pareto_optimal"] = not dominated

    all_points.sort(key=lambda x: int(x["spent_inr"]))
    return {
        "mode": active_mode,
        "metric_key": metric_key,
        "max_budget_inr": max_budget_inr,
        "points": all_points,
        "optimal_count": sum(1 for p in all_points if p["pareto_optimal"]),
    }
