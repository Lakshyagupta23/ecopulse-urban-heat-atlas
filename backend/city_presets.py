"""Multi-city preset registry for EcoPulse."""

from __future__ import annotations

from typing import Dict, List, Tuple

CITY_PRESETS: Dict[str, Dict[str, object]] = {
    "cp_delhi": {
        "id": "cp_delhi",
        "name": "Connaught Place, New Delhi",
        "short_name": "Connaught Place",
        "center": {"lat": 28.6315, "lon": 77.2167},
        "bbox": {"south": 28.6180, "north": 28.6450, "west": 77.2015, "east": 77.2320},
        "summer_temp_c": 43.0,
        "summer_rh_pct": 28.0,
        "grid_file": "cp_grid.json",
        "weather_file": "cp_weather.json",
        "landmarks": [
            ("Central Park (Inner Circle)", 28.6328, 77.2197),
            ("Rajiv Chowk (Block B / C)", 28.6315, 77.2167),
            ("Barakhamba Road", 28.6296, 77.2248),
            ("Janpath Market", 28.6272, 77.2188),
            ("Jantar Mantar", 28.6271, 77.2166),
            ("Minto Road / Kamla Market", 28.6392, 77.2215),
            ("Paharganj East Fringe", 28.6410, 77.2072),
            ("Patel Chowk Metro", 28.6229, 77.2139),
            ("Palika Bazaar Plaza", 28.6316, 77.2185),
            ("Outer Circle - Connaught Circus", 28.6345, 77.2193),
            ("Sansad Marg (Parliament St)", 28.6256, 77.2122),
            ("Baba Kharak Singh Marg", 28.6295, 77.2098),
            ("Hanuman Mandir / Shankar Mkt", 28.6334, 77.2140),
            ("Chelmsford Road", 28.6395, 77.2135),
            ("New Delhi Railway Fringe", 28.6426, 77.2195),
            ("Bengali Market", 28.6294, 77.2304),
            ("Mandi House Circle", 28.6258, 77.2335),
            ("Tolstoy Marg", 28.6263, 77.2232),
            ("Kasturba Gandhi Marg", 28.6240, 77.2225),
            ("Ferozshah Road", 28.6218, 77.2252),
        ],
    },
    "ghaziabad_ipec": {
        "id": "ghaziabad_ipec",
        "name": "Indirapuram / Sahibabad, Ghaziabad",
        "short_name": "Ghaziabad (IPEC)",
        "center": {"lat": 28.6448, "lon": 77.3679},
        "bbox": {"south": 28.6320, "north": 28.6580, "west": 77.3530, "east": 77.3820},
        "summer_temp_c": 42.8,
        "summer_rh_pct": 29.0,
        "grid_file": "ghaziabad_grid.json",
        "weather_file": "ghaziabad_weather.json",
        "landmarks": [
            ("IPEC Campus Area", 28.6448, 77.3726),
            ("Shipra Mall Sector", 28.6345, 77.3698),
            ("Vaishali Metro Hub", 28.6497, 77.3398),
            ("Kaushambi / Pacific Mall", 28.6455, 77.3260),
            ("Habitat Centre Indirapuram", 28.6378, 77.3670),
            ("Ahinsa Khand 2", 28.6410, 77.3755),
            ("Niti Khand", 28.6400, 77.3585),
            ("Shakti Khand", 28.6455, 77.3610),
        ],
    },
    "hauz_khas": {
        "id": "hauz_khas",
        "name": "Hauz Khas & Deer Park, Delhi",
        "short_name": "Hauz Khas",
        "center": {"lat": 28.5494, "lon": 77.2001},
        "bbox": {"south": 28.5365, "north": 28.5625, "west": 77.1855, "east": 77.2145},
        "summer_temp_c": 42.2,
        "summer_rh_pct": 30.0,
        "grid_file": "hauz_khas_grid.json",
        "weather_file": "hauz_khas_weather.json",
        "landmarks": [
            ("Deer Park Lake", 28.5542, 77.1965),
            ("Hauz Khas Village", 28.5535, 77.1942),
            ("IIT Delhi Main Gate", 28.5450, 77.1926),
            ("Hauz Khas Metro", 28.5432, 77.2066),
            ("Green Park Market", 28.5585, 77.2065),
            ("Safdarjung Enclave", 28.5620, 77.1945),
        ],
    },
    "bengaluru_mg": {
        "id": "bengaluru_mg",
        "name": "MG Road & Cubbon Park, Bengaluru",
        "short_name": "Bengaluru CBD",
        "center": {"lat": 12.9756, "lon": 77.6066},
        "bbox": {"south": 12.9625, "north": 12.9885, "west": 77.5915, "east": 77.6215},
        "summer_temp_c": 36.8,
        "summer_rh_pct": 42.0,
        "grid_file": "bengaluru_grid.json",
        "weather_file": "bengaluru_weather.json",
        "landmarks": [
            ("Cubbon Park", 12.9763, 77.5929),
            ("MG Road Metro", 12.9756, 77.6066),
            ("Brigade Road", 12.9718, 77.6075),
            ("Vidhana Soudha", 12.9797, 77.5912),
            ("Chinnaswamy Stadium", 12.9788, 77.5996),
            ("Ashok Nagar", 12.9675, 77.6095),
        ],
    },
}


import json
from pathlib import Path


CUSTOM_REGISTRY_PATH = Path(__file__).resolve().parent.parent / "data" / "custom_cities.json"


def _load_custom_cities() -> Dict[str, Dict[str, object]]:
    if not CUSTOM_REGISTRY_PATH.exists():
        return {}
    try:
        raw = json.loads(CUSTOM_REGISTRY_PATH.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def register_custom_city(spec: Dict[str, object]) -> None:
    CUSTOM_REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    current = _load_custom_cities()
    current[str(spec["id"])] = spec
    CUSTOM_REGISTRY_PATH.write_text(json.dumps(current, indent=2), encoding="utf-8")


def get_city_spec(city_id: str) -> Dict[str, object] | None:
    if city_id in CITY_PRESETS:
        return CITY_PRESETS[city_id]
    return _load_custom_cities().get(city_id)


def list_city_summaries() -> List[Dict[str, object]]:
    data_dir = Path(__file__).resolve().parent.parent / "data"
    merged = {**CITY_PRESETS, **_load_custom_cities()}
    out = []
    for cid, spec in merged.items():
        cached = (data_dir / str(spec["grid_file"])).exists()
        out.append(
            {
                "id": cid,
                "name": spec["name"],
                "short_name": spec["short_name"],
                "center": spec["center"],
                "cached": cached,
                "custom": cid.startswith("custom_"),
            }
        )
    return out


def get_city_landmarks(city_id: str) -> List[Tuple[str, float, float]]:
    spec = get_city_spec(city_id) or CITY_PRESETS["cp_delhi"]
    return [tuple(lm) for lm in spec["landmarks"]]  # type: ignore[misc,arg-type]
