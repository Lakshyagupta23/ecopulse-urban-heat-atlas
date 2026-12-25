"""Fetch real 10m Sentinel-2 NDVI and summer-only Landsat-9 30m LST for all 7 cities.

Saves observed per-cell satellite rasters into data/*_grid.json:
- s2_ndvi: real COPERNICUS/S2_SR_HARMONIZED 10m median NDVI (replaces OSM proxy)
- summer_lst_c: real LANDSAT/LC09/C02/T1_L2 April-June median LST (deg C)

Also writes data/gee_{city_id}_lst.json (summer-only calibration points).
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

import ee

BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent
DATA_DIR = ROOT_DIR / "data"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from city_presets import list_city_summaries  # noqa: E402

PROJECT_ID = "ecopulse-518815"


def _mask_s2_clouds(image: "ee.Image") -> "ee.Image":
    qa = image.select("QA60")
    cloud_bit = 1 << 10
    cirrus_bit = 1 << 11
    mask = qa.bitwiseAnd(cloud_bit).eq(0).And(qa.bitwiseAnd(cirrus_bit).eq(0))
    return image.updateMask(mask)


def _fetch_city_satellite(city_id: str, grid_path: Path) -> Dict[str, object]:
    grid = json.loads(grid_path.read_text(encoding="utf-8"))
    bbox = grid["bbox"]
    cells = grid["cells"]
    region = ee.Geometry.Rectangle([bbox["west"], bbox["south"], bbox["east"], bbox["north"]])

    # 1. Real 10m Sentinel-2 NDVI (all low-cloud scenes 2025-03 to 2026-11)
    s2 = (
        ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
        .filterBounds(region)
        .filterDate("2025-03-01", "2026-11-30")
        .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 20))
        .map(_mask_s2_clouds)
    )
    s2_count = int(s2.size().getInfo())
    s2_ndvi_img = s2.median().normalizedDifference(["B8", "B4"]).rename("s2_ndvi")

    # 2. Real summer-only (April-June 2025 & 2026) Landsat-9 30m LST
    l9_sum = (
        ee.ImageCollection("LANDSAT/LC09/C02/T1_L2")
        .filterBounds(region)
        .filter(ee.Filter.calendarRange(4, 6, "month"))
        .filterDate("2024-04-01", "2026-06-30")
        .filter(ee.Filter.lt("CLOUD_COVER", 25))
    )
    l9_col_name = "LANDSAT/LC09/C02/T1_L2"
    l9_count = int(l9_sum.size().getInfo())
    if l9_count < 3:
        # Fallback to Landsat-8+9 April-June (for cloudier hill stations like Shillong)
        l9_sum = (
            ee.ImageCollection("LANDSAT/LC09/C02/T1_L2")
            .merge(ee.ImageCollection("LANDSAT/LC08/C02/T1_L2"))
            .filterBounds(region)
            .filter(ee.Filter.calendarRange(3, 6, "month"))
            .filterDate("2023-03-01", "2026-06-30")
            .filter(ee.Filter.lt("CLOUD_COVER", 35))
        )
        l9_col_name = "LANDSAT/LC08+LC09/C02/T1_L2 (Mar-Jun)"
        l9_count = int(l9_sum.size().getInfo())

    l9_med = l9_sum.median()
    lst_img = l9_med.select("ST_B10").multiply(0.00341802).add(149.0).subtract(273.15).rename("summer_lst_c")
    l9_ndvi_img = l9_med.normalizedDifference(["SR_B5", "SR_B4"]).rename("l9_ndvi")

    stack = s2_ndvi_img.addBands(lst_img).addBands(l9_ndvi_img)

    # Sample exact cell centers using reduceRegions at 30m mean per 150m polygon!
    feats = [
        ee.Feature(
            ee.Geometry.Rectangle([
                c["bounds"][0][1],
                c["bounds"][0][0],
                c["bounds"][1][1],
                c["bounds"][1][0],
            ]),
            {"cell_id": c["id"]},
        )
        for c in cells
    ]
    fc = ee.FeatureCollection(feats)
    reduced = stack.reduceRegions(collection=fc, reducer=ee.Reducer.mean(), scale=30).getInfo()

    by_id: Dict[str, Dict[str, float]] = {}
    csv_lines = ["lat,lon,observed_lst_c,ndvi"]
    cell_map = {c["id"]: c for c in cells}

    s2_vals: List[float] = []
    lst_vals: List[float] = []
    for f in reduced.get("features") or []:
        props = f.get("properties") or {}
        cid = str(props.get("cell_id", ""))
        if cid not in cell_map:
            continue
        ndv = props.get("s2_ndvi")
        lst = props.get("summer_lst_c")
        entry: Dict[str, float] = {}
        if ndv is not None and -0.4 <= float(ndv) <= 0.95:
            val = round(float(ndv), 3)
            entry["s2_ndvi"] = val
            s2_vals.append(val)
        if lst is not None and 10.0 <= float(lst) <= 72.0:
            val_l = round(float(lst), 2)
            entry["summer_lst_c"] = val_l
            lst_vals.append(val_l)
            cc = cell_map[cid]
            csv_lines.append(f"{cc['lat']:.5f},{cc['lon']:.5f},{val_l:.2f},{entry.get('s2_ndvi', 0.0):.3f}")
        by_id[cid] = entry

    # Persist directly inside grid JSON cells
    for c in cells:
        sat = by_id.get(c["id"], {})
        if "s2_ndvi" in sat:
            c["s2_ndvi"] = sat["s2_ndvi"]
        if "summer_lst_c" in sat:
            c["summer_lst_c"] = sat["summer_lst_c"]

    grid.setdefault("data_quality", {})
    grid["data_quality"]["ndvi_source"] = "Sentinel-2 10m (observed)" if len(s2_vals) >= 350 else "OSM morphology proxy"
    grid["data_quality"]["summer_lst_source"] = l9_col_name if len(lst_vals) >= 300 else "Unavailable"
    grid["satellite_meta"] = {
        "s2_collection": "COPERNICUS/S2_SR_HARMONIZED",
        "s2_scenes": s2_count,
        "s2_cells_covered": len(s2_vals),
        "l9_collection": l9_col_name,
        "l9_scenes": l9_count,
        "l9_cells_covered": len(lst_vals),
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    grid_path.write_text(json.dumps(grid, indent=2), encoding="utf-8")

    # Update summer-only calibration CSV cache used by Research Lab
    if len(csv_lines) >= 20:
        gee_path = DATA_DIR / f"gee_{city_id}_lst.json"
        gee_path.write_text(
            json.dumps(
                {
                    "city_id": city_id,
                    "collection": l9_col_name,
                    "scene_count": l9_count,
                    "date_window": "Apr-Jun summer (2024-2026)",
                    "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
                    "csv_text": "\n".join(csv_lines),
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    return {
        "city_id": city_id,
        "s2_scenes": s2_count,
        "s2_cells": len(s2_vals),
        "s2_range": [min(s2_vals), max(s2_vals)] if s2_vals else None,
        "l9_col": l9_col_name,
        "l9_scenes": l9_count,
        "l9_cells": len(lst_vals),
        "l9_range": [min(lst_vals), max(lst_vals)] if lst_vals else None,
    }


def main() -> None:
    ee.Initialize(project=PROJECT_ID)
    from city_presets import get_city_spec

    for summary in list_city_summaries():
        cid = str(summary["id"])
        spec = get_city_spec(cid)
        if not spec:
            continue
        gp = DATA_DIR / str(spec["grid_file"])
        if not gp.exists():
            continue
        print(f"Fetching Sentinel-2 + Summer Landsat-9 for {cid} ({summary['short_name']})...", flush=True)
        info = _fetch_city_satellite(cid, gp)
        print("  DONE:", info, flush=True)


if __name__ == "__main__":
    main()
