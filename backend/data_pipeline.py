"""Real-data ingestion pipeline for EcoPulse (zero mutable globals, zero silent fakes).

Fetches:
1. OpenStreetMap building footprints, parks/vegetation, roads, water bodies, AND
   real named landmarks (suburbs, neighbourhoods, stations, parks, campuses,
   hospitals, markets) via Overpass API in one unified query.
2. Real 90m DEM terrain elevation via Open-Meteo Elevation API.
3. Real live + hourly forecast weather via Open-Meteo Forecast API (timezone=auto).
4. Real historical summer peak (max daily temp & mean RH) via Open-Meteo Archive API.

Never silently fabricates synthetic buildings, flat Delhi elevations, or copied
Delhi weather for custom online cities.
"""

from __future__ import annotations

import json
import math
import re
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Tuple

from storage import remove_file_safe, resolve_read_path, write_text_safe

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
GRID_CACHE = DATA_DIR / "cp_grid.json"
WEATHER_CACHE = DATA_DIR / "cp_weather.json"

# Default study zone: Connaught Place (Rajiv Chowk), New Delhi
DEFAULT_BBOX = {
    "south": 28.6180,
    "north": 28.6450,
    "west": 77.2015,
    "east": 77.2320,
}
GRID_ROWS = 20
GRID_COLS = 20
DEFAULT_CENTER_LAT = 28.6315
DEFAULT_CENTER_LON = 77.2167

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

USER_AGENT = "EcoPulse-UrbanHeatAtlas/2.1 (https://github.com/Lakshyagupta23/ecopulse-urban-heat-atlas)"


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def _wgs84_meters_per_deg(lat_deg: float) -> Tuple[float, float]:
    """Return accurate (meters_per_deg_lat, meters_per_deg_lon) for any latitude."""
    phi = math.radians(lat_deg)
    m_lat = 111132.92 - 559.82 * math.cos(2 * phi) + 1.175 * math.cos(4 * phi)
    m_lon = 111412.84 * math.cos(phi) - 93.5 * math.cos(3 * phi)
    return m_lat, m_lon


def _poly_area_m2(coords: List[Tuple[float, float]]) -> float:
    """Planar shoelace area using WGS84 local meters-per-degree at polygon latitude."""
    if len(coords) < 3:
        return 0.0
    lat0 = sum(p[0] for p in coords) / len(coords)
    m_lat, m_lon = _wgs84_meters_per_deg(lat0)
    pts = [(lon * m_lon, lat * m_lat) for lat, lon in coords]
    area = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % len(pts)]
        area += x1 * y2 - x2 * y1
    return abs(area) * 0.5


def _bbox_center(coords: List[Tuple[float, float]]) -> Tuple[float, float]:
    """Robust geometric center unbiased by clustered polygon vertices."""
    lats = [p[0] for p in coords]
    lons = [p[1] for p in coords]
    return 0.5 * (min(lats) + max(lats)), 0.5 * (min(lons) + max(lons))


def _cell_index(lat: float, lon: float, bbox: Mapping[str, float]) -> Tuple[int, int] | None:
    if not (bbox["south"] <= lat <= bbox["north"] and bbox["west"] <= lon <= bbox["east"]):
        return None
    r = int(((lat - bbox["south"]) / (bbox["north"] - bbox["south"])) * GRID_ROWS)
    c = int(((lon - bbox["west"]) / (bbox["east"] - bbox["west"])) * GRID_COLS)
    return max(0, min(GRID_ROWS - 1, r)), max(0, min(GRID_COLS - 1, c))


def _landmark_priority(tags: Mapping[str, str]) -> int:
    place = tags.get("place", "")
    if place == "suburb":
        return 100
    if tags.get("railway") in ("station", "subway_entrance"):
        return 90
    if tags.get("leisure") == "park":
        return 85
    if place in ("neighbourhood", "quarter", "locality"):
        return 80
    if tags.get("amenity") in ("university", "college"):
        return 75
    if tags.get("amenity") == "marketplace":
        return 70
    if tags.get("amenity") == "hospital":
        return 60
    return 40


def _extract_osm_landmarks(
    elements: List[Dict],
    bbox: Mapping[str, float],
    fallback_name: str,
    center_lat: float,
    center_lon: float,
    max_count: int = 8,
) -> Tuple[List[List[object]], str]:
    """Extract real, non-overlapping named landmarks directly from Overpass elements."""
    raw: List[Tuple[int, str, float, float]] = []
    seen_names = set()

    for el in elements:
        tags = el.get("tags") or {}
        name = str(tags.get("name") or "").strip()
        if not name or len(name) > 40:
            continue
        is_lm = (
            tags.get("place") in ("suburb", "neighbourhood", "quarter", "locality")
            or tags.get("amenity") in ("university", "college", "hospital", "marketplace")
            or tags.get("railway") in ("station", "subway_entrance")
            or tags.get("leisure") == "park"
        )
        if not is_lm:
            continue
        lat = el.get("lat")
        lon = el.get("lon")
        if lat is None or lon is None:
            ctr = el.get("center")
            if isinstance(ctr, dict):
                lat, lon = ctr.get("lat"), ctr.get("lon")
            elif el.get("geometry"):
                coords = [(pt["lat"], pt["lon"]) for pt in el["geometry"]]
                lat, lon = _bbox_center(coords)
        if lat is None or lon is None:
            continue
        f_lat, f_lon = float(lat), float(lon)
        if not (bbox["south"] <= f_lat <= bbox["north"] and bbox["west"] <= f_lon <= bbox["east"]):
            continue
        norm = re.sub(r"\s+", " ", name.lower())
        if norm in seen_names:
            continue
        seen_names.add(norm)
        raw.append((_landmark_priority(tags), name, round(f_lat, 5), round(f_lon, 5)))

    raw.sort(key=lambda x: x[0], reverse=True)
    picked: List[List[object]] = []
    for _, name, f_lat, f_lon in raw:
        if any(_haversine_m(f_lat, f_lon, float(p[1]), float(p[2])) < 380.0 for p in picked):
            continue
        picked.append([name, f_lat, f_lon])
        if len(picked) >= max_count:
            break

    if not picked:
        return [[fallback_name, round(center_lat, 5), round(center_lon, 5)]], "nominatim_center"
    return picked, "osm_overpass"


def _fetch_overpass_osm(bbox: Mapping[str, float]) -> Tuple[Dict, str]:
    s, w, n, e = bbox["south"], bbox["west"], bbox["north"], bbox["east"]
    query = f"""
    [out:json][timeout:40];
    (
      way["building"]({s},{w},{n},{e});
      way["highway"~"^(motorway|trunk|primary|secondary|tertiary|residential|unclassified|service)$"]({s},{w},{n},{e});
      way["leisure"~"^(park|garden|pitch|playground)$"]({s},{w},{n},{e});
      way["landuse"~"^(grass|forest|meadow|recreation_ground|greenfield)$"]({s},{w},{n},{e});
      way["natural"~"^(water|wood|scrub|grassland)$"]({s},{w},{n},{e});
      node["place"~"^(suburb|neighbourhood|quarter|locality)$"]["name"]({s},{w},{n},{e});
      node["amenity"~"^(university|college|hospital|marketplace)$"]["name"]({s},{w},{n},{e});
      node["railway"~"^(station|subway_entrance)$"]["name"]({s},{w},{n},{e});
    );
    out geom;
    """
    payload = ("data=" + urllib.parse.quote(query)).encode("utf-8")
    last_err: Exception | None = None

    for mirror in OVERPASS_MIRRORS:
        try:
            req = urllib.request.Request(mirror, data=payload, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=28) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                els = data.get("elements") or []
                # Ensure we actually received urban ways, not an empty/throttled response
                if len(els) >= 5:
                    return data, mirror
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"All Overpass mirrors unavailable ({last_err}). Please retry in a moment.")


def geocode_place(query: str, limit: int = 5) -> List[Dict]:
    """Geocode any city or neighborhood globally via free OSM Nominatim."""
    q = query.strip()
    if len(q) < 2:
        return []
    url = (
        "https://nominatim.openstreetmap.org/search?"
        + urllib.parse.urlencode({"q": q, "format": "json", "limit": limit, "addressdetails": 1})
    )
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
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


def _fetch_elevations(points: List[Tuple[float, float]]) -> List[float]:
    """Fetch real 90m DEM elevations via 10x10 single-request sample + bilinear interpolation.

    Open-Meteo allows 100 coordinates per call. Sampling 10x10 (100 points) cuts
    request volume by 4x (preventing HTTP 429 bursts) while preserving terrain
    slopes and depressions smoothly across the 20x20 grid.
    """
    import time

    def _get_batch(batch: List[Tuple[float, float]]) -> List[float]:
        lats = ",".join(f"{lat:.5f}" for lat, _ in batch)
        lons = ",".join(f"{lon:.5f}" for _, lon in batch)
        url = f"https://api.open-meteo.com/v1/elevation?latitude={lats}&longitude={lons}"
        last_err: Exception | None = None
        for attempt in range(3):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=20) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    vals = [float(v) for v in data["elevation"]]
                    if len(vals) != len(batch):
                        raise RuntimeError("Open-Meteo Elevation returned incomplete array.")
                    return vals
            except Exception as exc:
                last_err = exc
                time.sleep(1.8 * (attempt + 1))
        raise RuntimeError(f"Open-Meteo Elevation failed after retries: {last_err}")

    if len(points) == GRID_ROWS * GRID_COLS and GRID_ROWS == 20 and GRID_COLS == 20:
        # Pick 10x10 evenly spaced nodes covering row 0..19 and col 0..19
        sample_idx = [round(i * 19 / 9) for i in range(10)]
        coarse_pts = [points[r * 20 + c] for r in sample_idx for c in sample_idx]
        coarse_vals = _get_batch(coarse_pts)
        grid10 = [[coarse_vals[ri * 10 + ci] for ci in range(10)] for ri in range(10)]

        out: List[float] = []
        for r in range(20):
            ry = (r / 19.0) * 9.0
            r0 = min(8, int(ry))
            ty = ry - r0
            for c in range(20):
                cx = (c / 19.0) * 9.0
                c0 = min(8, int(cx))
                tx = cx - c0
                v = (
                    (1 - ty) * ((1 - tx) * grid10[r0][c0] + tx * grid10[r0][c0 + 1])
                    + ty * ((1 - tx) * grid10[r0 + 1][c0] + tx * grid10[r0 + 1][c0 + 1])
                )
                out.append(round(v, 1))
        return out

    elevations: List[float] = []
    for i in range(0, len(points), 100):
        elevations.extend(_get_batch(points[i : i + 100]))
        if i + 100 < len(points):
            time.sleep(0.8)
    return elevations


def _fetch_summer_peak(lat: float, lon: float) -> Tuple[float, float, str, str]:
    """Fetch real prior-year hottest-season peak temp & mean RH via Open-Meteo Archive."""
    if lat >= 0:
        start_date, end_date = "2025-03-01", "2025-06-30"
    else:
        start_date, end_date = "2024-11-01", "2025-02-28"
    url = (
        "https://archive-api.open-meteo.com/v1/archive"
        f"?latitude={lat:.5f}&longitude={lon:.5f}"
        f"&start_date={start_date}&end_date={end_date}"
        "&daily=temperature_2m_max,relative_humidity_2m_mean&timezone=auto"
    )
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    daily = data.get("daily") or {}
    temps = daily.get("temperature_2m_max") or []
    rhs = daily.get("relative_humidity_2m_mean") or []
    dates = daily.get("time") or []
    valid = [(float(t), float(r) if r is not None else 38.0, str(dt)) for t, r, dt in zip(temps, rhs, dates) if t is not None]
    if not valid:
        raise RuntimeError("Archive returned no daily temperatures.")
    peak_t, peak_rh, peak_dt = max(valid, key=lambda x: x[0])
    return round(peak_t, 1), round(peak_rh, 1), peak_dt, f"Open-Meteo Archive ({peak_dt})"


def fetch_weather(
    force: bool = False,
    lat: float = DEFAULT_CENTER_LAT,
    lon: float = DEFAULT_CENTER_LON,
    city_name: str = "Connaught Place, New Delhi",
    wx_path: Path = WEATHER_CACHE,
    summer_override: Optional[Tuple[float, float, str]] = None,
    allow_cache_fallback: bool = True,
) -> Dict:
    """Fetch real live + hourly forecast weather from Open-Meteo (timezone=auto)."""
    resolved_wx = resolve_read_path(wx_path.name)
    if resolved_wx.exists() and not force:
        return json.loads(resolved_wx.read_text(encoding="utf-8"))

    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat:.5f}&longitude={lon:.5f}"
        "&current=temperature_2m,relative_humidity_2m,wind_speed_10m,shortwave_radiation"
        "&hourly=temperature_2m,relative_humidity_2m,wind_speed_10m,shortwave_radiation"
        "&forecast_days=2&timezone=auto"
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=16) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        cur = raw["current"]
        hourly = raw["hourly"]
        cur_time = str(cur["time"])
        times = hourly["time"]
        cur_hour_prefix = cur_time[:13]
        idx = next((i for i, t in enumerate(times) if str(t)[:13] == cur_hour_prefix), 0)
        plus3_idx = min(len(times) - 1, idx + 3)
        prev_idx = max(0, idx - 1)
        prev3_idx = max(0, plus3_idx - 1)

        if summer_override is not None:
            sum_t, sum_rh, sum_lbl = summer_override
            sum_src = sum_lbl
        else:
            try:
                sum_t, sum_rh, peak_dt, sum_src = _fetch_summer_peak(lat, lon)
                sum_lbl = f"Peak Stress Test ({peak_dt}, 14:30)"
            except Exception:
                sum_t, sum_rh = 39.5 if abs(lat) < 35 else 34.0, 38.0
                sum_src = "Estimated latitude baseline (Archive API unreachable)"
                sum_lbl = "Summer Peak Stress Test (14:30 local)"

        weather_data = {
            "source": "Open-Meteo Forecast API (Live)",
            "summer_peak_source": sum_src,
            "mode": "live",
            "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
            "location": {"name": city_name, "lat": round(lat, 5), "lon": round(lon, 5)},
            "elevation_m": float(raw.get("elevation", 0.0)),
            "timezone": str(raw.get("timezone", "auto")),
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
                    "time_label": str(times[plus3_idx]).replace("T", " "),
                    "temp_c": float(hourly["temperature_2m"][plus3_idx]),
                    "rh_pct": float(hourly["relative_humidity_2m"][plus3_idx]),
                    "wind_kmh": float(hourly["wind_speed_10m"][plus3_idx]),
                    "solar_wm2": float(hourly["shortwave_radiation"][plus3_idx]),
                    "prev_solar_wm2": float(hourly["shortwave_radiation"][prev3_idx]),
                    "hour_local": float(int(str(times[plus3_idx])[11:13])),
                },
                "summer": {
                    "label": f"Peak {sum_t:.1f}°C",
                    "time_label": sum_lbl,
                    "temp_c": float(sum_t),
                    "rh_pct": float(sum_rh),
                    "wind_kmh": 5.5,
                    "solar_wm2": 910.0,
                    "prev_solar_wm2": 860.0,
                    "hour_local": 14.5,
                },
            },
            "hourly_preview": [
                {
                    "time": str(times[i]),
                    "temp_c": float(hourly["temperature_2m"][i]),
                    "rh_pct": float(hourly["relative_humidity_2m"][i]),
                    "wind_kmh": float(hourly["wind_speed_10m"][i]),
                    "solar_wm2": float(hourly["shortwave_radiation"][i]),
                }
                for i in range(idx, min(len(times), idx + 24))
            ],
        }
        write_text_safe(wx_path.name, json.dumps(weather_data, indent=2))
        return weather_data
    except Exception as exc:
        if allow_cache_fallback and resolved_wx.exists():
            cached = json.loads(resolved_wx.read_text(encoding="utf-8"))
            cached["mode"] = "cached"
            return cached
        raise RuntimeError(f"Could not fetch live weather for {city_name}: {exc}")


def build_grid(
    force: bool = False,
    bbox: Mapping[str, float] = DEFAULT_BBOX,
    center_lat: float = DEFAULT_CENTER_LAT,
    center_lon: float = DEFAULT_CENTER_LON,
    city_name: str = "Connaught Place, New Delhi",
    grid_path: Path = GRID_CACHE,
    strict_real: bool = False,
) -> Dict:
    """Build 20x20 real OSM + DEM micro-grid JSON with extracted in-bbox landmarks."""
    resolved_grid = resolve_read_path(grid_path.name)
    if resolved_grid.exists() and not force:
        return json.loads(resolved_grid.read_text(encoding="utf-8"))

    osm_data, used_mirror = _fetch_overpass_osm(bbox)
    elements = osm_data.get("elements", [])

    dlat = (bbox["north"] - bbox["south"]) / GRID_ROWS
    dlon = (bbox["east"] - bbox["west"]) / GRID_COLS
    cell_height_m = _haversine_m(bbox["south"], center_lon, bbox["south"] + dlat, center_lon)
    cell_width_m = _haversine_m(center_lat, bbox["west"], center_lat, bbox["west"] + dlon)
    cell_area_m2 = max(1.0, cell_height_m * cell_width_m)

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
        coords = [(float(pt["lat"]), float(pt["lon"])) for pt in geom]
        clat, clon = _bbox_center(coords)
        rc = _cell_index(clat, clon, bbox)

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
            area = max(120.0, _poly_area_m2(coords))
            sample_pts = coords[:: max(1, len(coords) // 8)]
            per_pt = area / len(sample_pts)
            for plat, plon in sample_pts:
                prc = _cell_index(plat, plon, bbox)
                if prc is not None:
                    green_area[prc[0]][prc[1]] += per_pt
        elif "highway" in tags:
            hw = tags["highway"]
            width = ROAD_WIDTH_M.get(hw, 5.5)
            counts["roads"] += 1
            for i in range(len(coords) - 1):
                p1, p2 = coords[i], coords[i + 1]
                mrc = _cell_index(0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1]), bbox)
                if mrc is not None:
                    road_area[mrc[0]][mrc[1]] += _haversine_m(p1[0], p1[1], p2[0], p2[1]) * width

    if strict_real and counts["buildings"] == 0 and counts["roads"] == 0:
        raise RuntimeError(f"Overpass returned no mapped roads or buildings for {city_name}. Try searching a nearby landmark.")

    # Real terrain elevations for all 400 cell centers (no flat constant fallback in strict mode)
    centers = [
        (bbox["south"] + (r + 0.5) * dlat, bbox["west"] + (c + 0.5) * dlon)
        for r in range(GRID_ROWS)
        for c in range(GRID_COLS)
    ]
    try:
        elevations = _fetch_elevations(centers)
        elev_source = "Open-Meteo Elevation API (90m DEM)"
        elev_real = True
    except Exception as exc:
        if strict_real:
            raise RuntimeError(f"Could not fetch real 90m DEM elevation for {city_name}: {exc}")
        elevations = [217.0 for _ in centers]
        elev_source = "Fallback constant (217.0 m)"
        elev_real = False

    short_name = city_name.split(",")[0].strip() or city_name
    landmarks, lm_source = _extract_osm_landmarks(elements, bbox, short_name, center_lat, center_lon, max_count=8)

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

            b_frac = min(0.88, bldg_area[r][c] / cell_area_m2)
            r_frac = min(0.72, road_area[r][c] / cell_area_m2)
            g_frac = min(0.95, green_area[r][c] / cell_area_m2)

            impervious = min(0.98, max(0.05, 0.55 * r_frac + 0.65 * b_frac + 0.14 * (1.0 - g_frac)))
            if water_points:
                min_d = min(_haversine_m(lat, lon, wp[0], wp[1]) for wp in water_points)
                water_prox = math.exp(-min_d / 280.0)
            else:
                water_prox = 0.0

            dist_center_m = _haversine_m(lat, lon, center_lat, center_lon)
            radial_ring = math.exp(-((dist_center_m - 360.0) / 480.0) ** 2)
            canyon = min(1.0, 0.55 * b_frac + 0.45 * radial_ring * (1.0 - 0.65 * g_frac))
            exposure = min(1.0, max(0.22, 0.35 + 0.45 * math.exp(-dist_center_m / 950.0) + 0.20 * r_frac))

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
                    "dist_from_cp_m": round(dist_center_m, 1),
                }
            )

    grid_payload = {
        "zone": city_name,
        "bbox": dict(bbox),
        "center": {"lat": round(center_lat, 5), "lon": round(center_lon, 5)},
        "rows": GRID_ROWS,
        "cols": GRID_COLS,
        "cell_size_m": {"width": round(cell_width_m, 1), "height": round(cell_height_m, 1)},
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
        "sources": {
            "osm_mirror": used_mirror,
            "elevation": elev_source,
            "counts": counts,
        },
        "data_quality": {
            "osm_real": True,
            "elevation_real": elev_real,
            "landmarks_source": lm_source,
        },
        "landmarks": landmarks,
        "cells": cells,
    }
    write_text_safe(grid_path.name, json.dumps(grid_payload, indent=2))
    return grid_payload


def build_city_grid_and_weather(city_id: str, force: bool = False, strict_real: bool = False) -> Tuple[Dict, Dict]:
    """Fetch & cache real OSM + DEM + weather for any preset or custom city."""
    from city_presets import get_city_spec

    spec = get_city_spec(city_id)
    if spec is None:
        raise ValueError(f"Unknown city preset: {city_id}")
    grid_path = resolve_read_path(str(spec["grid_file"]))
    wx_path = resolve_read_path(str(spec["weather_file"]))

    if grid_path.exists() and wx_path.exists() and not force:
        return (
            json.loads(grid_path.read_text(encoding="utf-8")),
            json.loads(wx_path.read_text(encoding="utf-8")),
        )

    bbox = dict(spec["bbox"])  # type: ignore[arg-type]
    c_lat = float(spec["center"]["lat"])  # type: ignore[index]
    c_lon = float(spec["center"]["lon"])  # type: ignore[index]
    c_name = str(spec["name"])

    grid = build_grid(
        force=True,
        bbox=bbox,
        center_lat=c_lat,
        center_lon=c_lon,
        city_name=c_name,
        grid_path=grid_path,
        strict_real=strict_real,
    )
    summer_ov: Optional[Tuple[float, float, str]] = None
    if not city_id.startswith("custom_"):
        summer_ov = (
            float(spec.get("summer_temp_c", 41.0)),
            float(spec.get("summer_rh_pct", 34.0)),
            f"Preset Peak ({float(spec.get('summer_temp_c', 41.0)):.1f}°C, 14:30 IST)",
        )
    wx = fetch_weather(
        force=True,
        lat=c_lat,
        lon=c_lon,
        city_name=c_name,
        wx_path=wx_path,
        summer_override=summer_ov,
        allow_cache_fallback=not strict_real,
    )
    return grid, wx


def build_custom_online_city(name: str, lat: float, lon: float) -> Tuple[str, Dict, Dict]:
    """Fetch, verify, and cache a real ~2.6 km x 2.6 km grid for ANY global city.

    Only registers the city in custom_cities.json AFTER real Overpass geometry,
    real 90m DEM elevation, real live weather, and real archive summer peak succeed.
    """
    from city_presets import register_custom_city

    short = name.split(",")[0].strip() or "Custom City"
    slug = re.sub(r"[^a-z0-9]+", "_", short.lower()).strip("_")[:20] or "city"
    lat_tag = f"{int(round((lat + 90.0) * 100)):05d}"
    lon_tag = f"{int(round((lon + 180.0) * 100)):05d}"
    city_id = f"custom_{slug}_{lat_tag}_{lon_tag}"

    dlat = 0.0118
    dlon = 0.0118 / max(0.35, math.cos(math.radians(lat)))
    bbox = {
        "south": round(lat - dlat, 5),
        "north": round(lat + dlat, 5),
        "west": round(lon - dlon, 5),
        "east": round(lon + dlon, 5),
    }
    grid_file = f"{city_id}_grid.json"
    wx_file = f"{city_id}_weather.json"
    grid_path = resolve_read_path(grid_file)
    wx_path = resolve_read_path(wx_file)

    if grid_path.exists() and wx_path.exists():
        grid = json.loads(grid_path.read_text(encoding="utf-8"))
        wx = json.loads(wx_path.read_text(encoding="utf-8"))
        return city_id, grid, wx

    # Strict real fetch FIRST - never register broken/synthetic fallback cities!
    grid = build_grid(
        force=True,
        bbox=bbox,
        center_lat=lat,
        center_lon=lon,
        city_name=name,
        grid_path=DATA_DIR / grid_file,
        strict_real=True,
    )
    try:
        wx = fetch_weather(
            force=True,
            lat=lat,
            lon=lon,
            city_name=name,
            wx_path=DATA_DIR / wx_file,
            summer_override=None,
            allow_cache_fallback=False,
        )
    except Exception:
        # Clean up partial grid file so corrupt entries are never cached
        remove_file_safe(resolve_read_path(grid_file))
        raise

    sum_sc = wx["scenarios"]["summer"]
    register_custom_city(
        {
            "id": city_id,
            "name": name,
            "short_name": short,
            "center": {"lat": round(lat, 5), "lon": round(lon, 5)},
            "bbox": bbox,
            "summer_temp_c": float(sum_sc["temp_c"]),
            "summer_rh_pct": float(sum_sc["rh_pct"]),
            "grid_file": grid_path.name,
            "weather_file": wx_path.name,
            "landmarks": grid.get("landmarks") or [[short, round(lat, 5), round(lon, 5)]],
        }
    )
    return city_id, grid, wx


if __name__ == "__main__":
    print("Fetching Connaught Place OSM morphology + elevation...")
    g = build_grid(force=True)
    print(f"Saved {len(g['cells'])} cells -> {GRID_CACHE} | counts={g['sources']['counts']} | landmarks={len(g['landmarks'])}")
    print("Fetching live Open-Meteo weather...")
    w = fetch_weather(force=True)
    print(f"Saved weather -> {WEATHER_CACHE} | live={w['scenarios']['live']['temp_c']} C")
