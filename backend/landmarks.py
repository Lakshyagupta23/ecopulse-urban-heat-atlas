"""Real Connaught Place landmark naming and plain-English heat explainers."""

from __future__ import annotations

import math
from typing import Dict, List, Mapping, Tuple

# Real coordinates of key Connaught Place & adjacent New Delhi landmarks
CP_LANDMARKS: List[Tuple[str, float, float]] = [
    ("Central Park (Inner Circle)", 28.63280, 77.21971),
    ("Rajiv Chowk Metro (Inner Circle)", 28.63280, 77.21960),
    ("Palika Bazaar Plaza", 28.6316, 77.2185),
    ("Outer Circle - Connaught Circus", 28.6345, 77.2193),
    ("Barakhamba Road", 28.62804, 77.22784),
    ("Janpath Market", 28.62906, 77.21890),
    ("Jantar Mantar", 28.62718, 77.21662),
    ("Sansad Marg (Parliament St)", 28.6256, 77.2122),
    ("Baba Kharak Singh Marg", 28.6295, 77.2098),
    ("Hanuman Mandir / Shankar Mkt", 28.6334, 77.2140),
    ("Minto Road", 28.63812, 77.22363),
    ("Chelmsford Road", 28.6395, 77.2135),
    ("Paharganj", 28.63870, 77.21690),
    ("New Delhi Railway Fringe", 28.6426, 77.2195),
    ("Bengali Market", 28.6294, 77.2304),
    ("Mandi House Circle", 28.6258, 77.2335),
    ("Tolstoy Marg", 28.6263, 77.2232),
    ("Kasturba Gandhi Marg", 28.6240, 77.2225),
    ("Ferozshah Road", 28.6218, 77.2252),
    ("Patel Chowk Metro", 28.62340, 77.21450),
    ("Bangla Sahib Corridor", 28.6265, 77.2090),
    ("Gole Market Fringe", 28.6332, 77.2055),
    ("Panchkuian Marg", 28.6378, 77.2082),
    ("Rama Krishna Ashram Marg", 28.6394, 77.2086),
    ("Thomson Road / Rouse Ave", 28.6358, 77.2278),
]


def _dist_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def _cardinal_dir(lat: float, lon: float, ref_lat: float, ref_lon: float) -> str:
    dy = lat - ref_lat
    dx = lon - ref_lon
    if abs(dy) < 0.0007 and abs(dx) < 0.0007:
        return "Center"
    ns = "N" if dy > 0.0005 else ("S" if dy < -0.0005 else "")
    ew = "E" if dx > 0.0005 else ("W" if dx < -0.0005 else "")
    return ns + ew if (ns or ew) else "Center"


def describe_cell(
    cell: Mapping[str, float],
    city_id: str = "cp_delhi",
    override_landmarks: List[Tuple[str, float, float]] | None = None,
) -> Dict[str, str]:
    """Return human-readable landmark name, plain-English heat reason, and tip."""
    from city_presets import get_city_landmarks

    lat = float(cell["lat"])
    lon = float(cell["lon"])
    landmarks = (
        override_landmarks
        if override_landmarks
        else (get_city_landmarks(city_id) if city_id != "cp_delhi" else CP_LANDMARKS)
    )
    best_name, best_lat, best_lon = min(
        landmarks, key=lambda lm: _dist_m(lat, lon, lm[1], lm[2])
    )
    d = _dist_m(lat, lon, best_lat, best_lon)
    direction = _cardinal_dir(lat, lon, best_lat, best_lon)
    if d < 120:
        zone_name = best_name
    else:
        zone_name = f"{best_name} ({direction})"

    bldg = float(cell["building_density"]) * 100.0
    imp = float(cell["road_impervious"]) * 100.0
    green = float(cell["green_cover"]) * 100.0
    exp = float(cell["exposure_weight"])

    if green >= 35.0:
        why_hot = (
            f"Relatively cooler zone: {green:.0f}% park/tree cover shades surfaces and offsets "
            f"nearby urban heat ({imp:.0f}% paved)."
        )
        best_action_hint = "Preserve existing canopy and add understory shrubs at paved edges."
    elif imp >= 65.0 and green <= 10.0:
        why_hot = (
            f"High heat trap: {imp:.0f}% paved asphalt/buildings absorb afternoon sun with only "
            f"{green:.0f}% tree shade."
        )
        best_action_hint = (
            "Ideal for native shade trees along footpaths or a de-paved pocket plaza."
            if bldg < 38.0
            else "Dense roof area: pair high-albedo cool roof coating with roadside shade trees."
        )
    elif bldg >= 35.0:
        why_hot = (
            f"Dense built block: {bldg:.0f}% building footprint stores solar heat and releases it "
            f"slowly into adjacent streets."
        )
        best_action_hint = "Best suited for reflective cool-roof coatings plus perimeter canopy trees."
    else:
        why_hot = (
            f"Moderate heat exposure: {imp:.0f}% paved surface and {green:.0f}% greenery create "
            f"steady afternoon warming."
        )
        best_action_hint = "Targeted street-tree planting along sunny footpaths gives fast relief."

    footfall_label = "High Footfall" if exp >= 0.68 else ("Moderate Footfall" if exp >= 0.48 else "Lower Footfall")

    return {
        "zone_name": zone_name,
        "landmark_near": best_name,
        "why_hot": why_hot,
        "best_action_hint": best_action_hint,
        "footfall_label": footfall_label,
    }


HOW_TO_DEPLOY = {
    "tree": {
        "title": "Street Trees (~10 Mature-Eq. Shade Cluster)",
        "where": "South & West sides of footpaths, parking margins, and wide radial road dividers.",
        "how": "Plant native Delhi drought-hardy species (Neem, Amaltas, Jamun, Peepal) at 6-8 m spacing with permeable tree pits (1.5 m x 1.5 m) so rainwater reaches roots.",
        "timeline": "2-4 weeks to plant; partial shade in 2 yrs, peak cooling in 5-7 yrs.",
        "maintenance": "Drip/manual watering first 2 summers + annual dry-branch pruning.",
    },
    "cool_roof": {
        "title": "Cool / High-Albedo Reflective Roof Coating",
        "where": "Flat concrete rooftops of dense commercial blocks, offices, and market corridors.",
        "how": "Clean and waterproof roof slab, then apply 2 coats of white solar-reflective elastomeric paint (SRI >= 90) or lime-based traditional cooling finish.",
        "timeline": "3-7 days per building block; immediate cooling impact on Day 1.",
        "maintenance": "Rinse dust before May peak heat; recoat every 4-5 years.",
    },
    "pocket_park": {
        "title": "De-Paved Permeable Pocket Park",
        "where": "Underused concrete corners, wide plaza islands, and high-footfall Metro exit edges.",
        "how": "Replace dark asphalt with interlocking permeable pavers, raised shaded planters, native canopy trees, benches, and drinking-water/misting points.",
        "timeline": "6-10 weeks civil + planting work; high immediate pedestrian relief.",
        "maintenance": "Shared municipal / RWA upkeep for irrigation and litter clearing.",
    },
}
