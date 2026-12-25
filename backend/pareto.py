"""Multi-objective Pareto frontier generator (Cooling vs. Cost vs. Equity)."""

from __future__ import annotations

from typing import Dict, List, Mapping, Sequence, Tuple

from optimizer import INTERVENTION_CATALOG, apply_interventions_to_temps, is_eligible
from physics_model import intervention_cooling_c


def generate_pareto_frontier(
    cells: Sequence[Mapping[str, float]],
    base_deltas: Mapping[str, float],
    max_budget_inr: int,
    ambient_temp_c: float,
    cost_overrides: Mapping[str, int] | None = None,
) -> Dict[str, object]:
    """Generate non-dominated cooling plans across budget & equity objectives.

    Sweeps budget caps and equity weights (0 = pure cooling-per-rupee,
    1 = strongly prioritizes high-footfall exposed zones) and filters out
    strictly dominated solutions to produce a true Pareto frontier.
    """
    cost_map: Dict[str, int] = {
        k: max(2000, int((cost_overrides or {}).get(k, int(v["cost_inr"]))))
        for k, v in INTERVENTION_CATALOG.items()
    }
    by_rc = {(int(c["row"]), int(c["col"])): str(c["id"]) for c in cells}
    by_id = {str(c["id"]): c for c in cells}
    base_exp = sum(max(0.0, float(base_deltas[str(c["id"])])) * float(c["exposure_weight"]) for c in cells) or 1.0

    # Sweep (budget_fraction, equity_weight, balanced_flag)
    configs: List[Tuple[float, float, str]] = [
        (0.20, 0.0, "Starter Eco"),
        (0.35, 0.2, "Low Cost"),
        (0.50, 0.0, "Mid Cost-Optimal"),
        (0.50, 0.8, "Mid Equity-First"),
        (0.70, 0.3, "Balanced Growth"),
        (0.70, 1.0, "High Equity"),
        (0.85, 0.2, "Heavy Cooling"),
        (1.00, 0.0, "Max Cooling / ₹"),
        (1.00, 0.5, "Full Balanced"),
        (1.00, 1.0, "Max Pedestrian Equity"),
    ]

    all_points: List[Dict[str, object]] = []
    for idx, (b_frac, eq_w, label) in enumerate(configs):
        b_cap = max(min(cost_map.values()), int(max_budget_inr * b_frac))
        cands: List[Tuple[float, str, str, int]] = []
        for cell in cells:
            cid = str(cell["id"])
            delta = float(base_deltas[cid])
            if delta < 0.20:
                continue
            r, col = int(cell["row"]), int(cell["col"])
            n_exp = sum(
                float(by_id[by_rc[(r + dr, col + dc)]]["exposure_weight"])
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
                if (r + dr, col + dc) in by_rc
            )
            exp_self = float(cell["exposure_weight"])
            equity_boost = 1.0 + eq_w * (exp_self * 2.2)

            for kind in ("tree", "cool_roof", "pocket_park"):
                if not is_eligible(cell, kind):
                    continue
                direct = intervention_cooling_c(cell, kind)
                spill = direct * float(INTERVENTION_CATALOG[kind]["spillover"])
                cost = cost_map[kind]
                sev = 0.65 + 0.35 * max(0.0, delta)
                benefit = (direct * (exp_self + 0.25) + spill * n_exp) * sev * equity_boost
                cands.append((benefit / (cost / 1000.0), cid, kind, cost))

        cands.sort(key=lambda x: x[0], reverse=True)
        rem = b_cap
        spent = 0
        used = set()
        placements: Dict[str, str] = {}
        counts = {"tree": 0, "cool_roof": 0, "pocket_park": 0}

        if "Balanced" in label and rem >= 70000:
            park_cap = int(rem * 0.22)
            p_spent = 0
            for _, cid, kind, cost in cands:
                if kind == "pocket_park" and cid not in used and p_spent + cost <= park_cap and cost <= rem:
                    placements[cid] = kind
                    used.add(cid)
                    rem -= cost
                    spent += cost
                    p_spent += cost
                    counts[kind] += 1

        for _, cid, kind, cost in cands:
            if cid in used or cost > rem:
                continue
            placements[cid] = kind
            used.add(cid)
            rem -= cost
            spent += cost
            counts[kind] += 1

        updated = apply_interventions_to_temps(cells, base_deltas, placements, ambient_temp_c)
        base_temps = [ambient_temp_c + float(base_deltas[str(c["id"])]) for c in cells]
        new_temps = [float(updated[str(c["id"])]["predicted_temp_c"]) for c in cells]
        mean_drop = round(sum(base_temps) / len(base_temps) - sum(new_temps) / len(new_temps), 3)
        peak_drop = round(max(base_temps) - max(new_temps), 3)
        after_exp = sum(max(0.0, float(updated[str(c["id"])]["delta_t_c"])) * float(c["exposure_weight"]) for c in cells)
        exp_cut = round(max(0.0, (base_exp - after_exp) / base_exp * 100.0), 2)

        all_points.append(
            {
                "id": f"p{idx}",
                "label": label,
                "spent_inr": spent,
                "equity_weight": eq_w,
                "mean_temp_drop_c": mean_drop,
                "peak_temp_drop_c": peak_drop,
                "exposure_reduction_pct": exp_cut,
                "counts": counts,
                "placements": placements,
                "efficiency_per_lakh": round(exp_cut / max(0.1, spent / 100000.0), 2),
            }
        )

    # Mark true Pareto-optimal points (maximize exposure_reduction_pct, minimize spent_inr)
    for p in all_points:
        dominated = any(
            q is not p
            and int(q["spent_inr"]) <= int(p["spent_inr"])
            and float(q["exposure_reduction_pct"]) >= float(p["exposure_reduction_pct"])
            and (
                int(q["spent_inr"]) < int(p["spent_inr"])
                or float(q["exposure_reduction_pct"]) > float(p["exposure_reduction_pct"])
            )
            for q in all_points
        )
        p["pareto_optimal"] = not dominated

    all_points.sort(key=lambda x: int(x["spent_inr"]))
    return {
        "max_budget_inr": max_budget_inr,
        "points": all_points,
        "optimal_count": sum(1 for p in all_points if p["pareto_optimal"]),
    }
