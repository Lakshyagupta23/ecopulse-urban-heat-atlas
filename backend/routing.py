"""Street-snapped OSM + grid-fallback Dijkstra Cool-Walk route finder.

Uses real walkable OSM road graphs (data/roads_{city_id}.json) when cached so
paths follow actual streets, footways, and alleys instead of jumping diagonally
across buildings. Falls back transparently to the 8-connected 150m grid when
no road graph is cached for a custom city.
"""

from __future__ import annotations

import heapq
import json
import math
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from storage import resolve_read_path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
_ROAD_CACHE: Dict[str, Dict] = {}


def _dist_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    h = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(h), math.sqrt(1.0 - h))


def _load_road_graph(city_id: Optional[str]) -> Optional[Dict]:
    if not city_id:
        return None
    if city_id in _ROAD_CACHE:
        return _ROAD_CACHE[city_id]
    path = resolve_read_path(f"roads_{city_id}.json")
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if int(data.get("node_count", 0)) >= 20 and int(data.get("edge_count", 0)) >= 20:
            _ROAD_CACHE[city_id] = data
            return data
    except Exception:
        return None
    return None


def _summarize_coords(
    coords: Sequence[List[float]],
    cell_ids: Sequence[str],
    by_id: Mapping[str, Mapping[str, float]],
    temps_by_id: Mapping[str, float],
    total_m: float,
) -> Dict[str, object]:
    temps = [float(temps_by_id[cid]) for cid in cell_ids if cid in temps_by_id]
    greens = [float(by_id[cid]["green_cover"]) * 100.0 for cid in cell_ids if cid in by_id]
    walk_min = total_m / 80.0
    # Deduplicate consecutive cell_ids for clean summary
    uniq_cells: List[str] = []
    for cid in cell_ids:
        if not uniq_cells or uniq_cells[-1] != cid:
            uniq_cells.append(cid)
    return {
        "cell_ids": uniq_cells,
        "coords": [[round(float(p[0]), 6), round(float(p[1]), 6)] for p in coords],
        "distance_m": round(total_m, 0),
        "walk_minutes": round(walk_min, 1),
        "avg_temp_c": round(sum(temps) / max(1, len(temps)), 2),
        "peak_temp_c": round(max(temps), 2) if temps else 0.0,
        "avg_green_pct": round(sum(greens) / max(1, len(greens)), 1),
    }


def _route_street_graph(
    road_graph: Dict,
    cells: Sequence[Mapping[str, float]],
    temps_by_id: Mapping[str, float],
    start_id: str,
    end_id: str,
) -> Dict[str, object]:
    by_id = {str(c["id"]): c for c in cells}
    nodes = road_graph["nodes"]
    edges = road_graph["edges"]

    s_cell = by_id[start_id]
    e_cell = by_id[end_id]
    s_lat, s_lon = float(s_cell["lat"]), float(s_cell["lon"])
    e_lat, e_lon = float(e_cell["lat"]), float(e_cell["lon"])

    start_node = min(range(len(nodes)), key=lambda i: (float(nodes[i][0]) - s_lat) ** 2 + (float(nodes[i][1]) - s_lon) ** 2)
    end_node = min(range(len(nodes)), key=lambda i: (float(nodes[i][0]) - e_lat) ** 2 + (float(nodes[i][1]) - e_lon) ** 2)

    adj: List[List[Tuple[int, float, str]]] = [[] for _ in range(len(nodes))]
    for u, v, d_m, cid in edges:
        ui, vi, dm, cs = int(u), int(v), float(d_m), str(cid)
        adj[ui].append((vi, dm, cs))
        adj[vi].append((ui, dm, cs))

    all_t = list(temps_by_id.values())
    min_t = min(all_t)
    span_t = max(0.3, max(all_t) - min_t)

    def _run_dijkstra(heat_weight: float) -> Tuple[List[List[float]], List[str], float]:
        dist: Dict[int, float] = {start_node: 0.0}
        prev: Dict[int, Tuple[int, float, str]] = {}
        pq: List[Tuple[float, int]] = [(0.0, start_node)]
        while pq:
            cost, cur = heapq.heappop(pq)
            if cur == end_node:
                break
            if cost > dist.get(cur, float("inf")):
                continue
            for nxt, seg_m, cid in adj[cur]:
                t_val = float(temps_by_id.get(cid, min_t))
                norm_heat = max(0.0, min(1.0, (t_val - min_t) / span_t))
                edge_cost = seg_m * (1.0 + heat_weight * (norm_heat ** 1.6))
                new_cost = cost + edge_cost
                if new_cost < dist.get(nxt, float("inf")):
                    dist[nxt] = new_cost
                    prev[nxt] = (cur, seg_m, cid)
                    heapq.heappush(pq, (new_cost, nxt))

        if end_node not in prev and end_node != start_node:
            return [], [], 0.0

        coords: List[List[float]] = []
        cids: List[str] = []
        total_m = 0.0
        cur_n = end_node
        while True:
            coords.append([float(nodes[cur_n][0]), float(nodes[cur_n][1])])
            cids.append(str(nodes[cur_n][2]))
            if cur_n == start_node:
                break
            par, seg_m, _ = prev[cur_n]
            total_m += seg_m
            cur_n = par
        coords.reverse()
        cids.reverse()
        return coords, cids, total_m

    fc, fcids, fdist = _run_dijkstra(0.0)
    cc, ccids, cdist = _run_dijkstra(2.8)
    if not fc or not cc:
        raise ValueError("Street graph disconnected for selected endpoints.")

    fastest = _summarize_coords(fc, fcids, by_id, temps_by_id, fdist)
    coolest = _summarize_coords(cc, ccids, by_id, temps_by_id, cdist)

    return {
        "start_id": start_id,
        "end_id": end_id,
        "route_mode": "street_graph",
        "fastest": fastest,
        "coolest": coolest,
        "comparison": {
            "temp_saved_c": round(float(fastest["avg_temp_c"]) - float(coolest["avg_temp_c"]), 2),
            "peak_saved_c": round(float(fastest["peak_temp_c"]) - float(coolest["peak_temp_c"]), 2),
            "extra_minutes": round(float(coolest["walk_minutes"]) - float(fastest["walk_minutes"]), 1),
            "extra_distance_m": round(float(coolest["distance_m"]) - float(fastest["distance_m"]), 0),
            "same_route": fastest["coords"] == coolest["coords"],
        },
    }


def _dijkstra_grid(
    by_rc: Dict[Tuple[int, int], Mapping[str, float]],
    temps_by_id: Mapping[str, float],
    start_rc: Tuple[int, int],
    end_rc: Tuple[int, int],
    heat_weight: float,
    min_temp: float,
    temp_span: float,
) -> Tuple[List[List[float]], List[str], float]:
    dirs = [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)]
    dist: Dict[Tuple[int, int], float] = {start_rc: 0.0}
    prev: Dict[Tuple[int, int], Tuple[Tuple[int, int], float]] = {}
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
            seg_m = _dist_m(float(cur_cell["lat"]), float(cur_cell["lon"]), float(nxt_cell["lat"]), float(nxt_cell["lon"]))
            norm_heat = max(0.0, min(1.0, (float(temps_by_id[str(nxt_cell["id"])]) - min_temp) / temp_span))
            edge_cost = seg_m * (1.0 + heat_weight * (norm_heat ** 1.6))
            new_cost = cost + edge_cost
            if new_cost < dist.get(nxt, float("inf")):
                dist[nxt] = new_cost
                prev[nxt] = (cur, seg_m)
                heapq.heappush(pq, (new_cost, nxt))

    coords: List[List[float]] = []
    cids: List[str] = []
    total_m = 0.0
    node = end_rc
    while node in prev or node == start_rc:
        cc = by_rc[node]
        coords.append([float(cc["lat"]), float(cc["lon"])])
        cids.append(str(cc["id"]))
        if node == start_rc:
            break
        par, seg_m = prev[node]
        total_m += seg_m
        node = par
    coords.reverse()
    cids.reverse()
    return coords, cids, total_m


def compute_cool_walk(
    cells: Sequence[Mapping[str, float]],
    temps_by_id: Mapping[str, float],
    start_id: str,
    end_id: str,
    city_id: Optional[str] = None,
) -> Dict[str, object]:
    by_id = {str(c["id"]): c for c in cells}
    if start_id not in by_id or end_id not in by_id:
        raise ValueError("Invalid start or end cell ID")

    rg = _load_road_graph(city_id)
    if rg is not None:
        try:
            return _route_street_graph(rg, cells, temps_by_id, start_id, end_id)
        except ValueError:
            pass

    by_rc = {(int(c["row"]), int(c["col"])): c for c in cells}
    s_cell, e_cell = by_id[start_id], by_id[end_id]
    start_rc = (int(s_cell["row"]), int(s_cell["col"]))
    end_rc = (int(e_cell["row"]), int(e_cell["col"]))
    all_t = list(temps_by_id.values())
    min_t = min(all_t)
    span_t = max(0.3, max(all_t) - min_t)

    fc, fcids, fdist = _dijkstra_grid(by_rc, temps_by_id, start_rc, end_rc, 0.0, min_t, span_t)
    cc, ccids, cdist = _dijkstra_grid(by_rc, temps_by_id, start_rc, end_rc, 2.4, min_t, span_t)
    fastest = _summarize_coords(fc, fcids, by_id, temps_by_id, fdist)
    coolest = _summarize_coords(cc, ccids, by_id, temps_by_id, cdist)

    return {
        "start_id": start_id,
        "end_id": end_id,
        "route_mode": "grid_corridor",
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
