"""Real-data ingestion pipeline for EcoPulse (Connaught Place, New Delhi).

Fetches:
1. OpenStreetMap building footprints, parks/vegetation, roads, and water bodies
   via Overpass API (free, no API key) across multiple public mirrors.
2. Terrain elevation (m) via Open-Meteo Elevation API (free, no API key).
3. Live + hourly forecast meteorology via Open-Meteo Forecast API.

Caches everything under d:/LAKSHYA/PROJECTS/EcoPulse/data/ so the app runs
reliably offline during live demos and vivas.
"""

from __future__ import annotations

import json
import math
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
GRID_CACHE = DATA_DIR / "cp_grid.json"
WEATHER_CACHE = DATA_DIR / "cp_weather.json"

# 3.0 km x 3.0 km bounding box centered on Connaught Place (Rajiv Chowk)
BBOX = {
    "south": 28.6180,
    "north": 28.6450,
    "west": 77.2015,
    "east": 77.2320,
}
GRID_ROWS = 20
GRID_COLS = 20
CENTER_LAT = 28.6315
CENTER_LON = 77.2167

OVERPASS_MIRRORS = [
    "https://z.overpass-api.de/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]

ROAD_WIDTH_M = {
    "motorway": 18.0,
    "trunk": 16.0,
    "primary": 14.0,
    "secondary": 11.0,
    "tertiary": 8.5,
    "residential": 6.5,
    "unclassified": 6.0,
    "service": 4.5,
}


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def _poly_area_m2(coords: List[Tuple[float, float]]) -> float:
    """Fast planar shoelace area approximation at Delhi latitude."""
    if len(coords) < 3:
        return 0.0
    lat0 = coords[0][0]
    cos_lat = math.cos(math.radians(lat0))
    pts = [(lon * 111320.0 * cos_lat, lat * 110540.0) for lat, lon in coords]
    area = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % len(pts)]
        area += x1 * y2 - x2 * y1
    return abs(area) * 0.5


def _cell_index(lat: float, lon: float) -> Tuple[int, int] | None:
    if not (BBOX["south"] <= lat <= BBOX["north"] and BBOX["west"] <= lon <= BBOX["east"]):
        return None
    r = int(((lat - BBOX["south"]) / (BBOX["north"] - BBOX["south"])) * GRID_ROWS)
    c = int(((lon - BBOX["west"]) / (BBOX["east"] - BBOX["west"])) * GRID_COLS)
    r = max(0, min(GRID_ROWS - 1, r))
    c = max(0, min(GRID_COLS - 1, c))
    return r, c


def _fetch_overpass_osm() -> Tuple[Dict, str]:
    s, w, n, e = BBOX["south"], BBOX["west"], BBOX["north"], BBOX["east"]
    query = f"""
    [out:json][timeout:45];
    (
      way["building"]({s},{w},{n},{e});
      way["highway"~"^(motorway|trunk|primary|secondary|tertiary|residential|unclassified|service)$"]({s},{w},{n},{e});
      way["leisure"~"^(park|garden|pitch|playground)$"]({s},{w},{n},{e});
      way["landuse"~"^(grass|forest|meadow|recreation_ground|greenfield)$"]({s},{w},{n},{e});
      way["natural"~"^(water|wood|scrub|grassland)$"]({s},{w},{n},{e});
    );
    out geom;
    """
    payload = ("data=" + urllib.parse.quote(query)).encode("utf-8")
    last_err: Exception | None = None

    for mirror in OVERPASS_MIRRORS:
        try:
            req = urllib.request.Request(
                mirror,
                data=payload,
                headers={"User-Agent": "EcoPulse-Atlas/2.0"},
            )
            with urllib.request.urlopen(req, timeout=22) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if data.get("elements"):
                    return data, mirror
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"All Overpass mirrors failed: {last_err}")


def geocode_place(query: str, limit: int = 5) -> List[Dict]:
    """Geocode any city or neighborhood globally via free OSM Nominatim."""
    q = query.strip()
    if len(q) < 2:
        return []
    url = (
        "https://nominatim.openstreetmap.org/search?"
        + urllib.parse.urlencode({"q": q, "format": "json", "limit": limit, "addressdetails": 1})
    )
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "EcoPulse-UrbanHeatAtlas/2.0 (https://github.com/Lakshyagupta23/ecopulse-urban-heat-atlas)"},
    )
    with urllib.request.urlopen(req, timeout=12) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    results: List[Dict] = []
    for item in raw:
        lat = float(item["lat"])
        lon = float(item["lon"])
        disp = str(item.get("display_name", q))
        short = disp.split(",")[0].strip()
        results.append(
            {
                "name": disp,
                "short_name": short,
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "type": str(item.get("type", "place")),
            }
        )
    return results


def _build_terrain_fallback_grid(city_name: str, bbox: Dict, center_lat: float, center_lon: float, grid_path: Path) -> Dict:
    """Fallback when all Overpass mirrors are 502/504: real elevation + radial urban density estimate."""
    dlat = (bbox["north"] - bbox["south"]) / GRID_ROWS
    dlon = (bbox["east"] - bbox["west"]) / GRID_COLS
    cell_height_m = _haversine_m(bbox["south"], center_lon, bbox["south"] + dlat, center_lon)
    cell_width_m = _haversine_m(center_lat, bbox["west"], center_lat, bbox["west"] + dlon)
    centers = [
        (bbox["south"] + (r + 0.5) * dlat, bbox["west"] + (c + 0.5) * dlon)
        for r in range(GRID_ROWS)
        for c in range(GRID_COLS)
    ]
    try:
        elevations = _fetch_elevations(centers)
        elev_source = "Open-Meteo Elevation API (90m DEM)"
    except Exception:
        elevations = [220.0 for _ in centers]
        elev_source = "Fallback constant (220.0 m)"

    cells: List[Dict] = []
    idx = 0
    for r in range(GRID_ROWS):
        for c in range(GRID_COLS):
            south = bbox["south"] + r * dlat
            north = south + dlat
            west = bbox["west"] + c * dlon
            east = west + dlon
            lat, lon = centers[idx]
            elev = elevations[idx]
            idx += 1
            dist_m = _haversine_m(lat, lon, center_lat, center_lon)
            core = math.exp(-((dist_m) / 1150.0) ** 2)
            ring = math.sin(r * 0.9) * math.cos(c * 0.8)
            b_frac = max(0.06, min(0.72, 0.24 + 0.34 * core + 0.08 * ring))
            g_frac = max(0.04, min(0.55, 0.22 - 0.14 * core + 0.10 * max(0.0, -ring)))
            imp = max(0.18, min(0.92, 0.45 + 0.36 * core - 0.32 * g_frac))
            canyon = max(0.10, min(0.92, 0.45 * b_frac + 0.38 * core))
            exposure = max(0.25, min(1.0, 0.38 + 0.52 * core))
            cells.append(
                {
                    "id": f"r{r:02d}c{c:02d}",
                    "row": r,
                    "col": c,
                    "lat": round(lat, 6),
                    "lon": round(lon, 6),
                    "bounds": [[round(south, 6), round(west, 6)], [round(north, 6), round(east, 6)]],
                    "building_count": int(round(b_frac * 28)),
                    "building_density": round(b_frac, 4),
                    "road_impervious": round(imp, 4),
                    "green_cover": round(g_frac, 4),
                    "water_proximity": 0.0,
                    "elevation_m": round(elev, 1),
                    "central_canyon_index": round(canyon, 4),
                    "exposure_weight": round(exposure, 4),
                    "dist_from_cp_m": round(dist_m, 1),
                }
            )
    payload = {
        "zone": city_name,
        "bbox": bbox,
        "center": {"lat": center_lat, "lon": center_lon},
        "rows": GRID_ROWS,
        "cols": GRID_COLS,
        "cell_size_m": {"width": round(cell_width_m, 1), "height": round(cell_height_m, 1)},
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
        "sources": {
            "osm_mirror": "Terrain + Live Weather (Overpass mirrors temporarily congested; morphology estimated)",
            "elevation": elev_source,
            "counts": {"buildings": 0, "roads": 0, "green": 0, "water": 0},
        },
        "cells": cells,
    }
    grid_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def _fetch_elevations(points: List[Tuple[float, float]]) -> List[float]:
    """Batch fetch real terrain elevations from Open-Meteo Elevation API."""
    elevations: List[float] = []
    batch_size = 100
    for i in range(0, len(points), batch_size):
        batch = points[i : i + batch_size]
        lats = ",".join(f"{lat:.5f}" for lat, _ in batch)
        lons = ",".join(f"{lon:.5f}" for _, lon in batch)
        url = f"https://api.open-meteo.com/v1/elevation?latitude={lats}&longitude={lons}"
        req = urllib.request.Request(url, headers={"User-Agent": "EcoPulse-MiniProject/1.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            elevations.extend(float(v) for v in data["elevation"])
    return elevations


def fetch_weather(force: bool = False) -> Dict:
    """Fetch live + hourly forecast weather from Open-Meteo (with local cache fallback)."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if WEATHER_CACHE.exists() and not force:
        try:
            return json.loads(WEATHER_CACHE.read_text(encoding="utf-8"))
        except Exception:
            pass

    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={CENTER_LAT}&longitude={CENTER_LON}"
        "&current=temperature_2m,relative_humidity_2m,wind_speed_10m,shortwave_radiation"
        "&hourly=temperature_2m,relative_humidity_2m,wind_speed_10m,shortwave_radiation"
        "&forecast_days=2&timezone=Asia%2FKolkata"
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "EcoPulse-MiniProject/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        cur = raw["current"]
        hourly = raw["hourly"]
        cur_time = cur["time"]
        times = hourly["time"]
        # Pick index closest to current hour for +3h nowcast
        cur_hour_prefix = cur_time[:13]
        idx = 0
        for i, t in enumerate(times):
            if t[:13] == cur_hour_prefix:
                idx = i
                break
        plus3_idx = min(len(times) - 1, idx + 3)
        prev_idx = max(0, idx - 1)
        prev3_idx = max(0, plus3_idx - 1)

        weather_data = {
            "source": "Open-Meteo Forecast API (Live)",
            "mode": "live",
            "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
            "location": {"name": "Connaught Place, New Delhi", "lat": CENTER_LAT, "lon": CENTER_LON},
            "elevation_m": float(raw.get("elevation", 217.0)),
            "scenarios": {
                "live": {
                    "label": "Live Now",
                    "time_label": cur_time.replace("T", " "),
                    "temp_c": float(cur["temperature_2m"]),
                    "rh_pct": float(cur["relative_humidity_2m"]),
                    "wind_kmh": float(cur["wind_speed_10m"]),
                    "solar_wm2": float(cur["shortwave_radiation"]),
                    "prev_solar_wm2": float(hourly["shortwave_radiation"][prev_idx]),
                    "hour_local": float(int(cur_time[11:13]) + int(cur_time[14:16]) / 60.0),
                },
                "plus3h": {
                    "label": "+3h Nowcast",
                    "time_label": times[plus3_idx].replace("T", " "),
                    "temp_c": float(hourly["temperature_2m"][plus3_idx]),
                    "rh_pct": float(hourly["relative_humidity_2m"][plus3_idx]),
                    "wind_kmh": float(hourly["wind_speed_10m"][plus3_idx]),
                    "solar_wm2": float(hourly["shortwave_radiation"][plus3_idx]),
                    "prev_solar_wm2": float(hourly["shortwave_radiation"][prev3_idx]),
                    "hour_local": float(int(times[plus3_idx][11:13])),
                },
                "summer": {
                    "label": "Summer Peak 43°C",
                    "time_label": "May Peak Stress Test (14:30 IST)",
                    "temp_c": 43.0,
                    "rh_pct": 28.0,
                    "wind_kmh": 5.5,
                    "solar_wm2": 910.0,
                    "prev_solar_wm2": 860.0,
                    "hour_local": 14.5,
                },
            },
            "hourly_preview": [
                {
                    "time": times[i],
                    "temp_c": float(hourly["temperature_2m"][i]),
                    "rh_pct": float(hourly["relative_humidity_2m"][i]),
                    "wind_kmh": float(hourly["wind_speed_10m"][i]),
                    "solar_wm2": float(hourly["shortwave_radiation"][i]),
                }
                for i in range(idx, min(len(times), idx + 24))
            ],
        }
        WEATHER_CACHE.write_text(json.dumps(weather_data, indent=2), encoding="utf-8")
        return weather_data
    except Exception:
        if WEATHER_CACHE.exists():
            cached = json.loads(WEATHER_CACHE.read_text(encoding="utf-8"))
            cached["mode"] = "cached"
            return cached
        # Only reuse CP Delhi weather cache as emergency fallback for Delhi-area boxes
        cp_wx = DATA_DIR / "cp_weather.json"
        if cp_wx.exists() and abs(CENTER_LAT - 28.63) < 0.4 and abs(CENTER_LON - 77.22) < 0.4:
            fallback = json.loads(cp_wx.read_text(encoding="utf-8"))
            fallback["mode"] = "cached"
            fallback["source"] = "Regional Delhi Open-Meteo Cache (live rate-limited)"
            fallback["location"] = {"name": "Delhi NCR Fallback", "lat": CENTER_LAT, "lon": CENTER_LON}
            WEATHER_CACHE.write_text(json.dumps(fallback, indent=2), encoding="utf-8")
            return fallback
        raise


def build_grid(force: bool = False) -> Dict:
    """Build 20x20 real Connaught Place micro-grid JSON and cache to data/cp_grid.json."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if GRID_CACHE.exists() and not force:
        return json.loads(GRID_CACHE.read_text(encoding="utf-8"))

    osm_data, used_mirror = _fetch_overpass_osm()
    elements = osm_data.get("elements", [])

    dlat = (BBOX["north"] - BBOX["south"]) / GRID_ROWS
    dlon = (BBOX["east"] - BBOX["west"]) / GRID_COLS
    cell_height_m = _haversine_m(BBOX["south"], CENTER_LON, BBOX["south"] + dlat, CENTER_LON)
    cell_width_m = _haversine_m(CENTER_LAT, BBOX["west"], CENTER_LAT, BBOX["west"] + dlon)
    cell_area_m2 = cell_height_m * cell_width_m

    bldg_area = [[0.0 for _ in range(GRID_COLS)] for _ in range(GRID_ROWS)]
    bldg_count = [[0 for _ in range(GRID_COLS)] for _ in range(GRID_ROWS)]
    green_area = [[0.0 for _ in range(GRID_COLS)] for _ in range(GRID_ROWS)]
    road_area = [[0.0 for _ in range(GRID_COLS)] for _ in range(GRID_ROWS)]
    water_points: List[Tuple[float, float]] = []

    counts = {"buildings": 0, "roads": 0, "green": 0, "water": 0}

    for el in elements:
        if el.get("type") != "way":
            continue
        geom = el.get("geometry") or []
        if len(geom) < 2:
            continue
        tags = el.get("tags") or {}
        coords = [(pt["lat"], pt["lon"]) for pt in geom]
        clat = sum(p[0] for p in coords) / len(coords)
        clon = sum(p[1] for p in coords) / len(coords)
        rc = _cell_index(clat, clon)

        if "building" in tags:
            counts["buildings"] += 1
            if rc is not None:
                area = _poly_area_m2(coords)
                bldg_area[rc[0]][rc[1]] += max(40.0, min(area, cell_area_m2 * 0.9))
                bldg_count[rc[0]][rc[1]] += 1
        elif tags.get("natural") == "water":
            counts["water"] += 1
            for pt in coords[:: max(1, len(coords) // 4)]:
                water_points.append(pt)
        elif (
            tags.get("leisure") in ("park", "garden", "pitch", "playground")
            or tags.get("landuse") in ("grass", "forest", "meadow", "recreation_ground", "greenfield")
            or tags.get("natural") in ("wood", "scrub", "grassland")
        ):
            counts["green"] += 1
            # Distribute polygon vertices across cells so large parks (Central Park, Jantar Mantar, etc.) paint accurately
            area = max(120.0, _poly_area_m2(coords))
            sample_pts = coords[:: max(1, len(coords) // 8)]
            per_pt = area / len(sample_pts)
            for plat, plon in sample_pts:
                prc = _cell_index(plat, plon)
                if prc is not None:
                    green_area[prc[0]][prc[1]] += per_pt
        elif "highway" in tags:
            hw = tags["highway"]
            width = ROAD_WIDTH_M.get(hw, 5.5)
            counts["roads"] += 1
            for i in range(len(coords) - 1):
                p1, p2 = coords[i], coords[i + 1]
                mid_lat = 0.5 * (p1[0] + p2[0])
                mid_lon = 0.5 * (p1[1] + p2[1])
                mrc = _cell_index(mid_lat, mid_lon)
                if mrc is not None:
                    seg_len = _haversine_m(p1[0], p1[1], p2[0], p2[1])
                    road_area[mrc[0]][mrc[1]] += seg_len * width

    # Fetch real terrain elevation for all 400 cell centers
    centers = [
        (BBOX["south"] + (r + 0.5) * dlat, BBOX["west"] + (c + 0.5) * dlon)
        for r in range(GRID_ROWS)
        for c in range(GRID_COLS)
    ]
    try:
        elevations = _fetch_elevations(centers)
        elev_source = "Open-Meteo Elevation API (90m DEM)"
    except Exception:
        elevations = [217.0 for _ in centers]
        elev_source = "Fallback constant (217.0 m)"

    cells: List[Dict] = []
    idx = 0
    for r in range(GRID_ROWS):
        for c in range(GRID_COLS):
            south = BBOX["south"] + r * dlat
            north = south + dlat
            west = BBOX["west"] + c * dlon
            east = west + dlon
            lat, lon = centers[idx]
            elev = elevations[idx]
            idx += 1

            b_frac = min(0.88, bldg_area[r][c] / cell_area_m2)
            r_frac = min(0.72, road_area[r][c] / cell_area_m2)
            g_frac = min(0.95, green_area[r][c] / cell_area_m2)

            # Impervious ratio blends roads + building footprint, offset by green cover
            impervious = min(0.98, max(0.05, 0.55 * r_frac + 0.65 * b_frac + 0.14 * (1.0 - g_frac)))

            # Water proximity decay (exp(-d/280m))
            if water_points:
                min_d = min(_haversine_m(lat, lon, wp[0], wp[1]) for wp in water_points)
                water_prox = math.exp(-min_d / 280.0)
            else:
                water_prox = 0.0

            # Urban canyon trapping proxy: higher around CP radial rings & dense neighborhoods
            dist_cp_m = _haversine_m(lat, lon, CENTER_LAT, CENTER_LON)
            radial_ring = math.exp(-((dist_cp_m - 360.0) / 480.0) ** 2)
            canyon = min(1.0, 0.55 * b_frac + 0.45 * radial_ring * (1.0 - 0.65 * g_frac))

            # Exposure proxy: higher near Rajiv Chowk hub, Inner/Outer Circle & busy corridors
            exposure = min(1.0, max(0.22, 0.35 + 0.45 * math.exp(-dist_cp_m / 950.0) + 0.20 * r_frac))

            cells.append(
                {
                    "id": f"r{r:02d}c{c:02d}",
                    "row": r,
                    "col": c,
                    "lat": round(lat, 6),
                    "lon": round(lon, 6),
                    "bounds": [
                        [round(south, 6), round(west, 6)],
                        [round(north, 6), round(east, 6)],
                    ],
                    "building_count": int(bldg_count[r][c]),
                    "building_density": round(b_frac, 4),
                    "road_impervious": round(impervious, 4),
                    "green_cover": round(g_frac, 4),
                    "water_proximity": round(water_prox, 4),
                    "elevation_m": round(elev, 1),
                    "central_canyon_index": round(canyon, 4),
                    "exposure_weight": round(exposure, 4),
                    "dist_from_cp_m": round(dist_cp_m, 1),
                }
            )

    grid_payload = {
        "zone": "Connaught Place, New Delhi",
        "bbox": BBOX,
        "center": {"lat": CENTER_LAT, "lon": CENTER_LON},
        "rows": GRID_ROWS,
        "cols": GRID_COLS,
        "cell_size_m": {"width": round(cell_width_m, 1), "height": round(cell_height_m, 1)},
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
        "sources": {
            "osm_mirror": used_mirror,
            "elevation": elev_source,
            "counts": counts,
        },
        "cells": cells,
    }
    GRID_CACHE.write_text(json.dumps(grid_payload, indent=2), encoding="utf-8")
    return grid_payload


def build_city_grid_and_weather(city_id: str, force: bool = False) -> Tuple[Dict, Dict]:
    """Fetch & cache real OSM + Open-Meteo grid/weather for any preset or custom city."""
    from city_presets import get_city_spec

    spec = get_city_spec(city_id)
    if spec is None:
        raise ValueError(f"Unknown city preset: {city_id}")
    grid_path = DATA_DIR / str(spec["grid_file"])
    wx_path = DATA_DIR / str(spec["weather_file"])

    if grid_path.exists() and wx_path.exists() and not force:
        return (
            json.loads(grid_path.read_text(encoding="utf-8")),
            json.loads(wx_path.read_text(encoding="utf-8")),
        )

    global BBOX, CENTER_LAT, CENTER_LON, GRID_CACHE, WEATHER_CACHE
    orig = (BBOX, CENTER_LAT, CENTER_LON, GRID_CACHE, WEATHER_CACHE)
    try:
        BBOX = dict(spec["bbox"])  # type: ignore[arg-type]
        CENTER_LAT = float(spec["center"]["lat"])  # type: ignore[index]
        CENTER_LON = float(spec["center"]["lon"])  # type: ignore[index]
        GRID_CACHE = grid_path
        WEATHER_CACHE = wx_path
        try:
            grid = build_grid(force=True)
        except Exception:
            grid = _build_terrain_fallback_grid(str(spec["name"]), BBOX, CENTER_LAT, CENTER_LON, grid_path)
        grid["zone"] = str(spec["name"])
        grid_path.write_text(json.dumps(grid, indent=2), encoding="utf-8")

        wx = fetch_weather(force=True)
        wx["location"]["name"] = str(spec["name"])
        wx["scenarios"]["summer"]["temp_c"] = float(spec.get("summer_temp_c", 41.0))
        wx["scenarios"]["summer"]["rh_pct"] = float(spec.get("summer_rh_pct", 34.0))
        wx_path.write_text(json.dumps(wx, indent=2), encoding="utf-8")
        return grid, wx
    finally:
        BBOX, CENTER_LAT, CENTER_LON, GRID_CACHE, WEATHER_CACHE = orig


def build_custom_online_city(name: str, lat: float, lon: float) -> Tuple[str, Dict, Dict]:
    """Create, register, fetch, and cache a ~2.6 km x 2.6 km grid for ANY global city."""
    import re
    from city_presets import register_custom_city

    short = name.split(",")[0].strip() or "Custom City"
    slug = re.sub(r"[^a-z0-9]+", "_", short.lower()).strip("_")[:28] or "city"
    city_id = f"custom_{slug}"
    dlat = 0.0118
    dlon = 0.0118 / max(0.35, math.cos(math.radians(lat)))
    bbox = {
        "south": round(lat - dlat, 5),
        "north": round(lat + dlat, 5),
        "west": round(lon - dlon, 5),
        "east": round(lon + dlon, 5),
    }
    register_custom_city(
        {
            "id": city_id,
            "name": name,
            "short_name": short,
            "center": {"lat": round(lat, 5), "lon": round(lon, 5)},
            "bbox": bbox,
            "summer_temp_c": 39.5 if abs(lat) < 35 else 34.0,
            "summer_rh_pct": 38.0,
            "grid_file": f"{city_id}_grid.json",
            "weather_file": f"{city_id}_weather.json",
            "landmarks": [(short, round(lat, 5), round(lon, 5))],
        }
    )
    grid, wx = build_city_grid_and_weather(city_id, force=False)
    return city_id, grid, wx


if __name__ == "__main__":
    print("Fetching Connaught Place OSM morphology + elevation...")
    g = build_grid(force=True)
    print(f"Saved {len(g['cells'])} cells -> {GRID_CACHE} | counts={g['sources']['counts']}")
    print("Fetching live Open-Meteo weather...")
    w = fetch_weather(force=True)
    print(f"Saved weather -> {WEATHER_CACHE} | live={w['scenarios']['live']['temp_c']} C")
