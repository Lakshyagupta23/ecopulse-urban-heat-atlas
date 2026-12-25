"""Fetch compact walkable OSM road graphs for street-snapped Cool-Walk routing.

Saves data/roads_{city_id}.json containing quantized graph nodes and weighted
edges tagged with cell_id so Dijkstra routes strictly along real walkable streets
instead of jumping diagonally through buildings.
"""

from __future__ import annotations

import json
import math
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, List, Tuple

BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent
DATA_DIR = ROOT_DIR / "data"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from city_presets import get_city_spec, list_city_summaries  # noqa: E402
from data_pipeline import OVERPASS_MIRRORS, USER_AGENT, _cell_index, _haversine_m  # noqa: E402


def _fetch_roads_osm(bbox: Dict[str, float]) -> Dict:
    s, w, n, e = bbox["south"], bbox["west"], bbox["north"], bbox["east"]
    query = f"""
    [out:json][timeout:35];
    (
      way["highway"~"^(footway|pedestrian|path|living_street|residential|unclassified|service|tertiary|secondary|primary|trunk|steps)$"]({s},{w},{n},{e});
    );
    out geom;
    """
    payload = ("data=" + urllib.parse.quote(query)).encode("utf-8")
    last_err: Exception | None = None
    for mirror in OVERPASS_MIRRORS:
        try:
            req = urllib.request.Request(mirror, data=payload, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if data.get("elements"):
                    return data
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"Road Overpass fetch failed: {last_err}")


def build_city_road_graph(city_id: str, grid: Dict) -> Dict:
    bbox = grid["bbox"]
    raw = _fetch_roads_osm(bbox)
    elements = raw.get("elements") or []

    # Snap nodes to ~12m precision so intersections connect cleanly while staying compact
    node_map: Dict[Tuple[int, int], int] = {}
    nodes: List[List[object]] = []  # [lat, lon, cell_id]
    edges: List[List[object]] = []  # [u, v, length_m, cell_id]
    edge_seen = set()

    def _get_node(lat: float, lon: float) -> int | None:
        rc = _cell_index(lat, lon, bbox)
        if rc is None:
            return None
        key = (round(lat * 8000), round(lon * 8000))
        if key in node_map:
            return node_map[key]
        nid = len(nodes)
        node_map[key] = nid
        nodes.append([round(lat, 6), round(lon, 6), f"r{rc[0]:02d}c{rc[1]:02d}"])
        return nid

    for el in elements:
        if el.get("type") != "way":
            continue
        geom = el.get("geometry") or []
        if len(geom) < 2:
            continue
        prev_u: int | None = None
        prev_pt: Tuple[float, float] | None = None
        for pt in geom:
            lat, lon = float(pt["lat"]), float(pt["lon"])
            u = _get_node(lat, lon)
            if u is not None and prev_u is not None and prev_pt is not None and u != prev_u:
                pair = (u, prev_u) if u < prev_u else (prev_u, u)
                if pair not in edge_seen:
                    edge_seen.add(pair)
                    dist_m = _haversine_m(prev_pt[0], prev_pt[1], lat, lon)
                    if 1.0 <= dist_m <= 600.0:
                        edges.append([u, prev_u, round(dist_m, 1), nodes[u][2]])
            prev_u = u
            prev_pt = (lat, lon)

    # Keep only largest connected component so Cool-Walk never hits dead-end islands
    adj: Dict[int, List[int]] = {i: [] for i in range(len(nodes))}
    for u, v, _, _ in edges:
        adj[int(u)].append(int(v))
        adj[int(v)].append(int(u))

    visited = set()
    best_comp = set()
    for start in range(len(nodes)):
        if start in visited or not adj[start]:
            continue
        stack = [start]
        comp = set()
        while stack:
            cur = stack.pop()
            if cur in comp:
                continue
            comp.add(cur)
            for nxt in adj[cur]:
                if nxt not in comp:
                    stack.append(nxt)
        visited.update(comp)
        if len(comp) > len(best_comp):
            best_comp = comp

    remap = {old: new for new, old in enumerate(sorted(best_comp))}
    clean_nodes = [nodes[old] for old in sorted(best_comp)]
    clean_edges = [
        [remap[int(u)], remap[int(v)], d, cid]
        for u, v, d, cid in edges
        if int(u) in remap and int(v) in remap
    ]

    out = {
        "city_id": city_id,
        "node_count": len(clean_nodes),
        "edge_count": len(clean_edges),
        "nodes": clean_nodes,
        "edges": clean_edges,
    }
    out_path = DATA_DIR / f"roads_{city_id}.json"
    out_path.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    return out


def main() -> None:
    for s in list_city_summaries():
        cid = str(s["id"])
        spec = get_city_spec(cid)
        if not spec:
            continue
        gp = DATA_DIR / str(spec["grid_file"])
        rp = DATA_DIR / f"roads_{cid}.json"
        if not gp.exists() or rp.exists():
            print(f"Skipping {cid} (exists={rp.exists()})", flush=True)
            continue
        grid = json.loads(gp.read_text(encoding="utf-8"))
        try:
            print(f"Building walkable road graph for {cid}...", flush=True)
            g = build_city_road_graph(cid, grid)
            print(f"  DONE {cid}: {g['node_count']} nodes, {g['edge_count']} edges", flush=True)
        except Exception as exc:
            print(f"  WARN {cid}: {exc}", flush=True)
        time.sleep(2.5)


if __name__ == "__main__":
    main()
