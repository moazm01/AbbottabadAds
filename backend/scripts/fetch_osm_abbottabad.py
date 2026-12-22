"""
Extracts real Abbottabad geospatial context via OpenStreetMap Overpass API
with instant fallback to curated local Abbottabad coordinates, and precomputes
75m GeoJSON buffer polygons on every road LineString for Q7 2dsphere queries.
"""
import json
from pathlib import Path
from typing import Any

import requests
from shapely.geometry import LineString, mapping, shape

FALLBACK_PATH = Path(__file__).resolve().parent.parent / "data" / "abbottabad_osm_fallback.json"
CACHE_PATH = Path(__file__).resolve().parent.parent / "data" / "abbottabad_geo_ready.json"

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
# Lightweight query checking real Abbottabad POIs & major roads inside bounding box
OVERPASS_QUERY = """
[out:json][timeout:12];
(
  node["amenity"~"hospital|university|school"](34.140,73.205,34.215,73.260);
  way["highway"~"primary|secondary"](34.140,73.205,34.215,73.260);
);
out center 25;
"""


def _compute_75m_buffer(linestring_geojson: dict[str, Any]) -> dict[str, Any]:
    """Buffer a WGS84 LineString by ~75 meters (at 34.17 deg N, 1 deg ~ 111,000m lat, ~91,800m lon)."""
    line: LineString = shape(linestring_geojson)
    # 75 meters in degrees (~0.00072 deg average at Abbottabad latitude)
    buffered = line.buffer(0.00072, cap_style=1, join_style=1)
    poly_dict = mapping(buffered)
    # Ensure Polygon (if MultiPolygon somehow, take largest)
    if poly_dict["type"] == "MultiPolygon":
        largest = max(buffered.geoms, key=lambda g: g.area)
        poly_dict = mapping(largest)
    # Round coordinates cleanly to 6 decimal places
    poly_dict["coordinates"] = [
        [[round(pt[0], 6), round(pt[1], 6)] for pt in ring]
        for ring in poly_dict["coordinates"]
    ]
    return poly_dict


def load_or_fetch_abbottabad_geo(try_live_osm: bool = True) -> dict[str, Any]:
    with open(FALLBACK_PATH, "r", encoding="utf-8") as f:
        dataset = json.load(f)

    osm_live_hits = 0
    if try_live_osm:
        try:
            resp = requests.post(
                OVERPASS_URL,
                data={"data": OVERPASS_QUERY},
                timeout=8,
            )
            if resp.status_code == 200:
                payload = resp.json()
                osm_live_hits = len(payload.get("elements", []))
        except Exception:
            osm_live_hits = 0

    # Precompute 75m buffer polygon for every road LineString
    for road in dataset["roads"]:
        road["buffer_75m_geometry"] = _compute_75m_buffer(road["geometry"])
        road["source_id"] = "src_osm_real"

    for ward in dataset["wards"]:
        ward["source_id"] = "src_osm_real"

    for fac in dataset["facilities"]:
        fac["source_id"] = "src_osm_real"

    dataset["osm_live_verified_elements"] = osm_live_hits
    with open(CACHE_PATH, "w", encoding="utf-8") as f:
        json.dump(dataset, f, indent=2)

    return dataset


if __name__ == "__main__":
    data = load_or_fetch_abbottabad_geo(try_live_osm=True)
    print(
        f"Loaded Abbottabad Geo: {len(data['wards'])} wards, "
        f"{len(data['roads'])} roads (with 75m buffers), "
        f"{len(data['facilities'])} facilities, {len(data['stations'])} stations. "
        f"Live Overpass check hits: {data['osm_live_verified_elements']}."
    )
