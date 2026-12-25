"""Live ESP32 + DHT22/BME280 street-sensor validation store for EcoPulse."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Mapping, Sequence

from storage import read_text_if_exists, write_text_safe

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SENSORS_FILE = "sensor_readings.json"
SENSORS_PATH = DATA_DIR / SENSORS_FILE

ESP32_FIRMWARE_SNIPPET = """// EcoPulse ESP32 + DHT22 Live Telemetry Node
#include <WiFi.h>
#include <HTTPClient.h>
#include <DHT.h>

#define DHTPIN 4
#define DHTTYPE DHT22
DHT dht(DHTPIN, DHTTYPE);

const char* SSID = "YOUR_WIFI_NAME";
const char* PASS = "YOUR_WIFI_PASSWORD";
const char* ENDPOINT = "http://YOUR_LAPTOP_IP:8000/api/sensors/ingest";

void setup() {
  Serial.begin(115200);
  dht.begin();
  WiFi.begin(SSID, PASS);
  while (WiFi.status() != WL_CONNECTED) delay(400);
}

void loop() {
  float t = dht.readTemperature();
  float h = dht.readHumidity();
  if (!isnan(t) && !isnan(h)) {
    HTTPClient http;
    http.begin(ENDPOINT);
    http.addHeader("Content-Type", "application/json");
    String body = String("{\\"device_id\\":\\"esp32-ipec-01\\",\\"name\\":\\"IPEC Courtyard\\",")
      + "\\"city\\":\\"ghaziabad_ipec\\",\\"lat\\":28.6592,\\"lon\\":77.3400,"
      + "\\"temp_c\\":" + String(t, 2) + ",\\"rh_pct\\":" + String(h, 1) + "}";
    http.POST(body);
    http.end();
  }
  delay(60000); // push every 60 seconds
}
"""


def _load_all() -> List[Dict]:
    raw_text = read_text_if_exists(SENSORS_FILE)
    if raw_text is None:
        return []
    try:
        raw = json.loads(raw_text)
        return raw if isinstance(raw, list) else []
    except Exception:
        return []


def _save_all(items: List[Dict]) -> None:
    write_text_safe(SENSORS_FILE, json.dumps(items, indent=2))


def ingest_reading(reading: Dict) -> Dict:
    items = _load_all()
    entry = {
        **reading,
        "source": str(reading.get("source", "hardware")),
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    # Keep latest per device_id + history cap of 100
    items.append(entry)
    if len(items) > 100:
        items = items[-100:]
    _save_all(items)
    return entry


def clear_readings() -> None:
    _save_all([])


def _nearest_cell(cells: Sequence[Mapping[str, float]], lat: float, lon: float) -> Mapping[str, float]:
    def d2(c: Mapping[str, float]) -> float:
        return (float(c["lat"]) - lat) ** 2 + (float(c["lon"]) - lon) ** 2
    return min(cells, key=d2)


def validate_against_predictions(
    city_id: str,
    cells: Sequence[Mapping[str, float]],
    preds_by_id: Mapping[str, float],
) -> Dict[str, object]:
    items = [it for it in _load_all() if str(it.get("city", "cp_delhi")) == city_id]
    latest_by_dev: Dict[str, Dict] = {}
    for it in items:
        latest_by_dev[str(it["device_id"])] = it

    compared: List[Dict] = []
    errors: List[float] = []
    sq_errors: List[float] = []

    for dev_id, it in latest_by_dev.items():
        cell = _nearest_cell(cells, float(it["lat"]), float(it["lon"]))
        cid = str(cell["id"])
        pred_t = float(preds_by_id[cid])
        obs_t = float(it["temp_c"])
        err = obs_t - pred_t
        errors.append(err)
        sq_errors.append(err * err)
        compared.append(
            {
                "device_id": dev_id,
                "name": str(it.get("name", dev_id)),
                "cell_id": cid,
                "lat": float(it["lat"]),
                "lon": float(it["lon"]),
                "observed_c": round(obs_t, 2),
                "predicted_c": round(pred_t, 2),
                "error_c": round(err, 2),
                "rh_pct": float(it.get("rh_pct", 0.0)),
                "source": str(it.get("source", "hardware")),
                "recorded_at_utc": str(it.get("recorded_at_utc", "")),
            }
        )

    mae = round(sum(abs(e) for e in errors) / len(errors), 3) if errors else None
    bias = round(sum(errors) / len(errors), 3) if errors else None
    rmse = round(math.sqrt(sum(sq_errors) / len(sq_errors)), 3) if sq_errors else None

    return {
        "city_id": city_id,
        "count": len(compared),
        "mae_c": mae,
        "rmse_c": rmse,
        "bias_c": bias,
        "readings": compared,
        "firmware_snippet": ESP32_FIRMWARE_SNIPPET,
    }


def seed_demo_sensors(
    city_id: str,
    cells: Sequence[Mapping[str, float]],
    preds_by_id: Mapping[str, float],
) -> List[Dict]:
    """Seed 4 clearly labeled simulated demo nodes comparing shade vs asphalt vs roof."""
    sorted_cells = sorted(cells, key=lambda c: float(c["delta_t_c"]) if "delta_t_c" in c else float(c["road_impervious"]))
    picks = [
        ("sim-park-01", "[Demo] Park Shade Node", sorted_cells[8], -0.18),
        ("sim-mid-02", "[Demo] Footpath Node", sorted_cells[len(sorted_cells) // 2], 0.14),
        ("sim-hot-03", "[Demo] Asphalt Plaza Node", sorted_cells[-12], 0.31),
        ("sim-roof-04", "[Demo] Terrace Node", sorted_cells[-4], -0.09),
    ]
    out: List[Dict] = []
    for dev_id, name, cell, offset in picks:
        cid = str(cell["id"])
        obs = round(float(preds_by_id[cid]) + offset, 2)
        out.append(
            ingest_reading(
                {
                    "device_id": dev_id,
                    "name": name,
                    "city": city_id,
                    "lat": float(cell["lat"]),
                    "lon": float(cell["lon"]),
                    "temp_c": obs,
                    "rh_pct": 38.0,
                    "source": "simulated_demo",
                }
            )
        )
    return out
