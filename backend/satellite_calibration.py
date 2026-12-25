"""Landsat-9 / ECOSTRESS observed LST calibration & GEE export script generator."""

from __future__ import annotations

import csv
import io
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Mapping, Sequence

from storage import resolve_read_path, write_text_safe

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def get_gee_status(project_id: str | None = None) -> Dict[str, object]:
    """Check local Earth Engine library, OAuth token, and project ID readiness."""
    try:
        import ee  # noqa: F401
        lib_installed = True
    except ImportError:
        lib_installed = False

    creds_path = Path.home() / ".config" / "earthengine" / "credentials"
    token_exists = creds_path.exists()
    resolved_project = (project_id or os.environ.get("GEE_PROJECT_ID") or "").strip()

    return {
        "library_installed": lib_installed,
        "authenticated": token_exists,
        "project_id_configured": bool(resolved_project),
        "project_id": resolved_project,
        "ready": lib_installed and token_exists and bool(resolved_project),
    }


def fetch_live_landsat9_calibration(
    city_id: str,
    bbox: Mapping[str, float],
    cells: Sequence[Mapping[str, float]],
    preds_by_id: Mapping[str, float],
    project_id: str | None = None,
    force: bool = False,
) -> Dict[str, object]:
    """Fetch real Landsat-9 (with Landsat-8 fallback) 30m LST & NDVI via GEE."""
    cache_file = f"gee_{city_id}_lst.json"
    cache_path = resolve_read_path(cache_file)
    if cache_path.exists() and not force:
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        cal = calibrate_from_csv(str(cached["csv_text"]), cells, preds_by_id)
        return {
            **cal,
            "mode": "cached",
            "collection": cached.get("collection", "LANDSAT/LC09/C02/T1_L2"),
            "scene_count": cached.get("scene_count", 0),
            "date_window": cached.get("date_window", "2025-03-01 to 2026-11-30"),
            "csv_text": cached["csv_text"],
            "fetched_at_utc": cached.get("fetched_at_utc", ""),
        }

    status = get_gee_status(project_id)
    if not status["library_installed"]:
        raise RuntimeError("earthengine-api is not installed. Run: python -m pip install earthengine-api")
    if not status["authenticated"]:
        raise RuntimeError(
            "No local Earth Engine token found. Run in terminal: earthengine authenticate --project=YOUR_GCP_PROJECT_ID"
        )
    resolved_project = str(status["project_id"])
    if not resolved_project:
        raise RuntimeError("Missing GCP Project ID. Pass project_id or set GEE_PROJECT_ID.")

    import ee

    ee.Initialize(project=resolved_project)
    region = ee.Geometry.Rectangle([bbox["west"], bbox["south"], bbox["east"], bbox["north"]])

    date_start = "2025-03-01"
    date_end = "2026-11-30"
    used_col = "LANDSAT/LC09/C02/T1_L2"
    col = (
        ee.ImageCollection(used_col)
        .filterBounds(region)
        .filterDate(date_start, date_end)
        .filter(ee.Filter.lt("CLOUD_COVER", 20))
    )
    scene_count = int(col.size().getInfo())
    if scene_count == 0:
        used_col = "LANDSAT/LC08/C02/T1_L2"
        col = (
            ee.ImageCollection(used_col)
            .filterBounds(region)
            .filterDate(date_start, date_end)
            .filter(ee.Filter.lt("CLOUD_COVER", 25))
        )
        scene_count = int(col.size().getInfo())
    if scene_count == 0:
        raise RuntimeError("No low-cloud Landsat-8/9 scenes found for this bounding box and date window.")

    img = col.median()
    lst_c = img.select("ST_B10").multiply(0.00341802).add(149.0).subtract(273.15).rename("observed_lst_c")
    ndvi = img.normalizedDifference(["SR_B5", "SR_B4"]).rename("ndvi")
    sampled = lst_c.addBands(ndvi).sample(region=region, scale=180, numPixels=140, geometries=True).getInfo()

    features = sampled.get("features") or []
    csv_lines = ["lat,lon,observed_lst_c,ndvi"]
    for feat in features:
        coords = (feat.get("geometry") or {}).get("coordinates") or []
        props = feat.get("properties") or {}
        if len(coords) >= 2 and props.get("observed_lst_c") is not None:
            lst_val = float(props["observed_lst_c"])
            ndvi_val = float(props.get("ndvi", 0.0)) if props.get("ndvi") is not None else 0.0
            if 5.0 <= lst_val <= 75.0:
                csv_lines.append(f"{coords[1]:.5f},{coords[0]:.5f},{lst_val:.2f},{ndvi_val:.3f}")

    if len(csv_lines) < 4:
        raise RuntimeError("Too few valid thermal pixels returned from Earth Engine.")

    csv_text = "\n".join(csv_lines)
    fetched_at = datetime.now(timezone.utc).isoformat()
    write_text_safe(
        cache_file,
        json.dumps(
            {
                "city_id": city_id,
                "collection": used_col,
                "scene_count": scene_count,
                "date_window": f"{date_start} to {date_end}",
                "fetched_at_utc": fetched_at,
                "csv_text": csv_text,
            },
            indent=2,
        ),
    )

    cal = calibrate_from_csv(csv_text, cells, preds_by_id)
    return {
        **cal,
        "mode": "live",
        "collection": used_col,
        "scene_count": scene_count,
        "date_window": f"{date_start} to {date_end}",
        "csv_text": csv_text,
        "fetched_at_utc": fetched_at,
    }

GEE_EXPORT_SCRIPT = """// EcoPulse - Google Earth Engine Landsat-9 LST Export Script
// Paste into https://code.earthengine.google.com/ to export real 30m LST CSV for calibration
var bbox = ee.Geometry.Rectangle([77.2015, 28.6180, 77.2320, 28.6450]); // Connaught Place
var col = ee.ImageCollection('LANDSAT/LC09/C02/T1_L2')
  .filterBounds(bbox)
  .filterDate('2026-04-01', '2026-06-30')
  .filter(ee.Filter.lt('CLOUD_COVER', 15))
  .median();

var lstC = col.select('ST_B10').multiply(0.00341802).add(149.0).subtract(273.15).rename('observed_lst_c');
var ndvi = col.normalizedDifference(['SR_B5', 'SR_B4']).rename('ndvi');
var samples = lstC.addBands(ndvi).sample({ region: bbox, scale: 150, geometries: true });

Export.table.toDrive({
  collection: samples.map(function(f) {
    var coords = f.geometry().coordinates();
    return f.set({ lon: coords.get(0), lat: coords.get(1) });
  }),
  description: 'EcoPulse_Landsat9_CP_LST',
  selectors: ['lat', 'lon', 'observed_lst_c', 'ndvi'],
  fileFormat: 'CSV'
});
"""


def calibrate_from_csv(
    csv_text: str,
    cells: Sequence[Mapping[str, float]],
    preds_by_id: Mapping[str, float],
) -> Dict[str, object]:
    """Fit simple linear bias correction (obs = slope * pred + intercept) from LST CSV."""
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    pairs: List[tuple[float, float]] = []
    matched = 0

    for row in reader:
        try:
            lat = float(row.get("lat") or row.get("latitude") or "")
            lon = float(row.get("lon") or row.get("longitude") or "")
            obs = float(row.get("observed_lst_c") or row.get("temp_c") or row.get("lst_c") or "")
        except ValueError:
            continue
        cell = min(cells, key=lambda c: (float(c["lat"]) - lat) ** 2 + (float(c["lon"]) - lon) ** 2)
        pred = float(preds_by_id[str(cell["id"])])
        pairs.append((pred, obs))
        matched += 1

    if matched < 3:
        raise ValueError("Provide at least 3 valid CSV rows with headers: lat,lon,observed_lst_c")

    xs = [p[0] for p in pairs]
    ys = [p[1] for p in pairs]
    mx = sum(xs) / matched
    my = sum(ys) / matched
    denom = sum((x - mx) ** 2 for x in xs)
    slope = sum((x - mx) * (y - my) for x, y in pairs) / denom if denom > 1e-6 else 1.0
    intercept = my - slope * mx

    raw_rmse = math.sqrt(sum((y - x) ** 2 for x, y in pairs) / matched)
    cal_rmse = math.sqrt(sum((y - (slope * x + intercept)) ** 2 for x, y in pairs) / matched)
    bias = my - mx

    return {
        "matched_points": matched,
        "slope": round(slope, 4),
        "intercept": round(intercept, 4),
        "bias_c": round(bias, 3),
        "rmse_before_c": round(raw_rmse, 3),
        "rmse_after_c": round(cal_rmse, 3),
        "formula": f"T_calibrated = {slope:.3f} * T_model + ({intercept:+.2f})",
        "gee_script": GEE_EXPORT_SCRIPT,
    }
