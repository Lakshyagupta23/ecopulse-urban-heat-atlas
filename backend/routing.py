"""Dijkstra Cool-Walk route finder over the 400-cell urban micro-grid.

Compares:
1. Fastest Route (minimizes Euclidean walking distance).
2. Coolest Shaded Route (penalizes hot cells so pedestrians detour slightly
   through parks, shaded corridors, and newly placed cooling interventions).
"""

from __future__ import annotations

import heapq
import math
from typing import Dict, List, Mapping, Sequence, Tuple


def _dist_m(a: Mapping[str, float], b: Mapping[str, float]) -> float:
    r = 6371000.0
    p1, p2 = math.radians(float(a["lat"])), math.radians(float(b["lat"]))
    dp = math.radians(float(b["lat"]) - float(a["lat"]))
    dl = math.radians(float(b["lon"]) - float(a["lon"]))
    h = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(h), math.sqrt(1.0 - h))


def _dijkstra(
    by_rc: Dict[Tuple[int, int], Mapping[str, float]],
    temps_by_id: Mapping[str, float],
    start_rc: Tuple[int, int],
    end_rc: Tuple[int, int],
    heat_weight: float,
    min_temp: float,
    temp_span: float,
) -> List[Mapping[str, float]]:
    # 8-connected walking grid (cardinal + diagonal)
    dirs = [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)]
    dist: Dict[Tuple[int, int], float] = {start_rc: 0.0}
    prev: Dict[Tuple[int, int], Tuple[int, int]] = {}
    pq: List[Tuple[float, Tuple[int, int]]] = [(0.0, start_rc)]

    while pq:
        cost, cur = heapq.heappop(pq)
        if cur == end_rc:
            break
        if cost > dist.get(cur, float("inf")):
            continue
        cur_cell = by_rc[cur]
        for dr, dc in dirs:
            nxt = (cur[0] + dr, cur[1] + dc)
            if nxt not in by_rc:
                continue
            nxt_cell = by_rc[nxt]
            seg_m = _dist_m(cur_cell, nxt_cell)
            nid = str(nxt_cell["id"])
            norm_heat = max(0.0, min(1.0, (float(temps_by_id[nid]) - min_temp) / temp_span))
            edge_cost = seg_m * (1.0 + heat_weight * (norm_heat ** 1.6))
            new_cost = cost + edge_cost
            if new_cost < dist.get(nxt, float("inf")):
                dist[nxt] = new_cost
                prev[nxt] = cur
                heapq.heappush(pq, (new_cost, nxt))

    # Reconstruct path
    path_cells: List[Mapping[str, float]] = []
    node = end_rc
    while node in prev or node == start_rc:
        path_cells.append(by_rc[node])
        if node == start_rc:
            break
        node = prev[node]
    path_cells.reverse()
    return path_cells


def _summarize_path(path: Sequence[Mapping[str, float]], temps_by_id: Mapping[str, float]) -> Dict[str, object]:
    total_m = sum(_dist_m(path[i], path[i + 1]) for i in range(len(path) - 1)) if len(path) > 1 else 0.0
    temps = [float(temps_by_id[str(c["id"])]) for c in path]
    greens = [float(c["green_cover"]) * 100.0 for c in path]
    walk_min = total_m / 80.0  # ~4.8 km/h brisk city walking pace
    return {
        "cell_ids": [str(c["id"]) for c in path],
        "coords": [[round(float(c["lat"]), 6), round(float(c["lon"]), 6)] for c in path],
        "distance_m": round(total_m, 0),
        "walk_minutes": round(walk_min, 1),
        "avg_temp_c": round(sum(temps) / max(1, len(temps)), 2),
        "peak_temp_c": round(max(temps), 2),
        "avg_green_pct": round(sum(greens) / max(1, len(greens)), 1),
    }


def compute_cool_walk(
    cells: Sequence[Mapping[str, float]],
    temps_by_id: Mapping[str, float],
    start_id: str,
    end_id: str,
) -> Dict[str, object]:
    by_rc = {(int(c["row"]), int(c["col"])): c for c in cells}
    by_id = {str(c["id"]): c for c in cells}
    if start_id not in by_id or end_id not in by_id:
        raise ValueError("Invalid start or end cell ID")

    s_cell = by_id[start_id]
    e_cell = by_id[end_id]
    start_rc = (int(s_cell["row"]), int(s_cell["col"]))
    end_rc = (int(e_cell["row"]), int(e_cell["col"]))

    all_t = list(temps_by_id.values())
    min_t = min(all_t)
    span_t = max(0.3, max(all_t) - min_t)

    fastest_path = _dijkstra(by_rc, temps_by_id, start_rc, end_rc, heat_weight=0.0, min_temp=min_t, temp_span=span_t)
    coolest_path = _dijkstra(by_rc, temps_by_id, start_rc, end_rc, heat_weight=2.4, min_temp=min_t, temp_span=span_t)

    fastest = _summarize_path(fastest_path, temps_by_id)
    coolest = _summarize_path(coolest_path, temps_by_id)

    return {
        "start_id": start_id,
        "end_id": end_id,
        "fastest": fastest,
        "coolest": coolest,
        "comparison": {
            "temp_saved_c": round(float(fastest["avg_temp_c"]) - float(coolest["avg_temp_c"]), 2),
            "peak_saved_c": round(float(fastest["peak_temp_c"]) - float(coolest["peak_temp_c"]), 2),
            "extra_minutes": round(float(coolest["walk_minutes"]) - float(fastest["walk_minutes"]), 1),
            "extra_distance_m": round(float(coolest["distance_m"]) - float(fastest["distance_m"]), 0),
            "same_route": fastest["cell_ids"] == coolest["cell_ids"],
        },
    }
