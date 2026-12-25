"""Landsat-9 / ECOSTRESS observed LST calibration & GEE export script generator."""

from __future__ import annotations

import csv
import io
import math
from typing import Dict, List, Mapping, Sequence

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
