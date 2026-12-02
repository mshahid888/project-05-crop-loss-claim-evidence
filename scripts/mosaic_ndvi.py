"""Mosaic per-tile NDVI into district rasters, clip to the district polygon, compute difference.

Steps per date:
1. rasterio.merge the 4 tile NDVI GeoTIFFs (same CRS EPSG:32643, same 10 m grid).
2. Mask to the exact Sahiwal district polygon (GADM L3).
3. Write outputs/rasters/ndvi_<date>_<district>.tif (float32, nodata -9999).
Then: diff = post-event - pre-event over mutually-valid pixels.
Writes outputs/rasters/ndvi_diff_<post>_minus_<pre>.tif
and outputs/statistics/summary.json with per-date stats.
"""
import json
import os
import numpy as np
import rasterio
from rasterio.merge import merge
from rasterio.mask import mask
from rasterio.warp import transform_geom
from shapely.geometry import shape as shapely_shape

from claim_config import BOUNDARY, DATES, DISTRICT, POST, PRE, RASTER_NAMES, month_year

# Project root resolved from this script's location (portable; no hardcoded user paths).
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = f"{BASE}/data"
RAST = f"{BASE}/outputs/rasters"
STAT = f"{BASE}/outputs/statistics"
os.makedirs(RAST, exist_ok=True)
os.makedirs(STAT, exist_ok=True)

NODATA = -9999.0

with open(BOUNDARY) as f:
    gj = json.load(f)
geom = gj["features"][0]["geometry"]

# The GADM district polygon is EPSG:4326; the NDVI mosaics are EPSG:32643.
# Reproject the polygon BEFORE rasterio.mask.mask — masking with unprojected
# degrees against a metre-based raster would clip nothing (or the wrong place).
geom_utm = transform_geom("EPSG:4326", "EPSG:32643", geom, precision=6)
poly = shapely_shape(geom_utm)
district_km2 = poly.area / 1e6
print(f"{DISTRICT} district polygon (EPSG:32643): area = {district_km2:,.1f} km²")

mosaics = {}
for date in DATES:
    tiles = sorted([f"{DATA}/tiles/{f}" for f in os.listdir(f"{DATA}/tiles")
                    if f.startswith(f"ndvi_{date}_") and f.endswith(".tif")])
    assert len(tiles) == 4, f"expected 4 tiles for {date}, found {len(tiles)}: {tiles}"
    print(date, "merging", len(tiles), "tiles...")
    srcs = [rasterio.open(t) for t in tiles]
    arr, transform = merge(srcs, nodata=NODATA)
    profile = srcs[0].profile.copy()
    for s in srcs:
        s.close()
    profile.update({"transform": transform, "width": arr.shape[2],
                    "height": arr.shape[1], "tiled": True, "compress": "deflate"})
    tmp = f"{RAST}/_tmp_{date}.tif"
    with rasterio.open(tmp, "w", **profile) as dst:
        dst.write(arr)
    # exact polygon clip (reprojected polygon, not raw EPSG:4326 geometry)
    with rasterio.open(tmp) as src:
        clipped, ctrans = mask(src, [geom_utm], crop=True, nodata=NODATA)
    profile.update({"transform": ctrans, "width": clipped.shape[2],
                    "height": clipped.shape[1]})
    out = f"{RAST}/{RASTER_NAMES[date]}"
    with rasterio.open(out, "w", **profile) as dst:
        dst.write(clipped)
    os.remove(tmp)
    mosaics[date] = out
    v = clipped[0]
    vv = v[v != NODATA]
    print(f"{date}: {out} shape={v.shape} valid={len(vv)/v.size*100:.1f}% "
          f"NDVI mean={vv.mean():.4f} min={vv.min():.3f} max={vv.max():.3f}")
    assert vv.min() >= -1.0 and vv.max() <= 1.0
    valid_km2 = len(vv) * 100 / 1e6  # 10 m pixels -> km^2
    assert valid_km2 > 0.5 * district_km2, \
        f"clip captured only {valid_km2:.0f} km² of {district_km2:.0f} km² district — wrong geometry/CRS?"
    print(f"{date}: valid area = {valid_km2:,.0f} km² ({100*valid_km2/district_km2:.1f}% of district polygon)")

# difference: post - pre over mutually valid pixels
with rasterio.open(mosaics[DATES[0]]) as a, rasterio.open(mosaics[DATES[1]]) as b:
    assert a.transform == b.transform and a.shape == b.shape, "date grids differ!"
    ma = a.read(1).astype(np.float32)
    mb = b.read(1).astype(np.float32)
    prof = a.profile.copy()
valid = (ma != NODATA) & (mb != NODATA)
diff = np.full(ma.shape, NODATA, dtype=np.float32)
diff[valid] = mb[valid] - ma[valid]
prof.update({"dtype": "float32", "nodata": NODATA})
dout = f"{RAST}/{RASTER_NAMES['diff']}"
with rasterio.open(dout, "w", **prof) as dst:
    dst.write(diff, 1)

dv = diff[valid]
stats = {
    "crs": "EPSG:32643",
    "resolution_m": 10,
    "nodata": NODATA,
    "dates": {},
    "difference": {
        "definition": f"{month_year(POST[:7])} NDVI minus {month_year(PRE[:7])} NDVI, mutually-valid pixels only",
        "n_valid": int(valid.sum()),
        "min": round(float(dv.min()), 4), "max": round(float(dv.max()), 4),
        "mean": round(float(dv.mean()), 4), "median": round(float(np.median(dv)), 4),
        "std": round(float(dv.std()), 4),
        "pct_negative": round(float(100 * (dv < -0.05).mean()), 2),
        "pct_stable": round(float(100 * (np.abs(dv) <= 0.05).mean()), 2),
        "pct_positive": round(float(100 * (dv > 0.05).mean()), 2),
    },
}
for date in DATES:
    with rasterio.open(mosaics[date]) as src:
        v = src.read(1)
    vv = v[v != NODATA].astype(np.float32)
    stats["dates"][date] = {
        "file": os.path.basename(mosaics[date]),
        "n_valid": int(vv.size),
        "valid_pct": round(float(100 * vv.size / v.size), 2),
        "min": round(float(vv.min()), 4), "max": round(float(vv.max()), 4),
        "mean": round(float(vv.mean()), 4), "median": round(float(np.median(vv)), 4),
        "std": round(float(vv.std()), 4),
    }
with open(f"{STAT}/summary.json", "w") as f:
    json.dump(stats, f, indent=2)
print("difference written:", dout)
print(json.dumps(stats["difference"], indent=2))
