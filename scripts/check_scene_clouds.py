"""Measure how cloudy each candidate date is over the district itself.

Tile-level cloud cover describes a whole 110 km tile, so for scene selection this
reads the SCL band of every tile for each candidate date, places it on a 60 m grid
over the district polygon and reports the clear share.

Writes <claim folder>/data/scene_selection.json.

Run: CLAIM_DIR=examples/flood-aug-2025 python scripts/check_scene_clouds.py DATE [DATE ...]
"""
import json
import os
import sys
import tempfile

import numpy as np
import rasterio
import requests
from pystac_client import Client
from rasterio.features import bounds, geometry_mask
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject, transform_geom

from claim_config import AOI, BASE, BOUNDARY

CLEAR = [2, 4, 5, 6, 7]          # the SCL classes process_ndvi.py keeps
CLOUD = [3, 8, 9, 10]            # shadow, cloud, cirrus
TILES = ["MGRS-43RBP", "MGRS-43RBQ", "MGRS-43RCP", "MGRS-43RCQ"]
RES = 60

days = sys.argv[1:]
assert days, "give at least one date, e.g. 2025-08-07"

with open(BOUNDARY) as f:
    geom = transform_geom("EPSG:4326", "EPSG:32643", json.load(f)["features"][0]["geometry"])
left, bottom, right, top = bounds(geom)
transform = from_origin(left, top, RES, RES)
shape = (int((top - bottom) / RES) + 1, int((right - left) / RES) + 1)
inside = geometry_mask([geom], shape, transform, invert=True)

client = Client.open("https://earth-search.aws.element84.com/v1")
results = []
with tempfile.TemporaryDirectory() as tmp:
    for day in days:
        best = {}
        for item in client.search(collections=["sentinel-2-l2a"], bbox=AOI["bbox_wgs84"],
                                  datetime=f"{day}T00:00:00Z/{day}T23:59:59Z").items():
            p = item.properties
            tile = p.get("grid:code")
            nodata = p.get("s2:nodata_pixel_percentage") or 0
            if tile in TILES and (tile not in best or nodata < best[tile][0]):
                best[tile] = (nodata, item)
        mosaic = np.zeros(shape, np.uint8)
        for tile, (_, item) in sorted(best.items()):
            path = os.path.join(tmp, f"{item.id}.tif")
            response = requests.get(item.assets["scl"].href, timeout=300)
            response.raise_for_status()
            with open(path, "wb") as f:
                f.write(response.content)
            part = np.zeros(shape, np.uint8)
            with rasterio.open(path) as src:
                reproject(rasterio.band(src, 1), part, dst_transform=transform,
                          dst_crs="EPSG:32643", src_nodata=0, dst_nodata=0,
                          resampling=Resampling.nearest)
            mosaic = np.where(mosaic == 0, part, mosaic)
        v = mosaic[inside]
        row = {
            "date": day,
            "tiles": len(best),
            "district_clear_pct": round(float(100 * np.isin(v, CLEAR).mean()), 1),
            "district_cloud_shadow_pct": round(float(100 * np.isin(v, CLOUD).mean()), 1),
            "district_nodata_pct": round(float(100 * (v == 0).mean()), 1),
            "tile_cloud_cover_pct": {t[5:]: round(i.properties["eo:cloud_cover"], 4)
                                     for t, (_, i) in sorted(best.items())},
        }
        results.append(row)
        print(row, flush=True)

os.makedirs(f"{BASE}/data", exist_ok=True)
with open(f"{BASE}/data/scene_selection.json", "w") as f:
    json.dump({"grid_m": RES, "candidates": results}, f, indent=2)
