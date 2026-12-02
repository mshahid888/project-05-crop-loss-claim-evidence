"""Process per-tile NDVI: windowed COG reads, SCL masking, NDVI, per-tile GeoTIFFs.

Method:
- AOI bbox (EPSG:4326) -> tile CRS (EPSG:32643); read only the intersecting window.
- SCL (20 m) reprojected onto the EXACT 10 m B04/B08 window grid with
  rasterio.warp.reproject + Resampling.nearest (categorical data must not be
  interpolated). Destination shape/transform/CRS are taken from the B04/B08
  window itself, so no off-by-one shift is possible regardless of whether the
  window starts on an odd pixel.
- SCL mask: KEEP {2 dark-area, 4 vegetation, 5 bare-soil, 6 water, 7 unclassified};
  EXCLUDE {0 nodata, 1 saturated/defective, 3 cloud-shadow, 8/9 clouds, 10 cirrus, 11 snow}.
- Band NoData mask: Sentinel-2 L2A uses DN 0 as the band NoData value, so BOTH
  B04 and B08 must be > 0 for a pixel to be valid. The SCL mask alone does not
  catch these: SCL is 20 m, so a 10 m pixel whose reflectance is 0 can sit
  inside a 20 m SCL cell labelled vegetation or bare soil and leak through.
  A pixel with B04 = 0 and B08 > 0 evaluates to NDVI = exactly 1.0, which is an
  artefact of missing data rather than a measurement.
- Reflectance scaling: the AWS Earth Search "sentinel-cogs" archive publishes
  BOA-offset-applied reflectance (STAC item property
  earthsearch:boa_offset_applied = true), so reflectance = DN * 0.0001 with no
  additive term and the 0.0001 factor cancels in the NDVI ratio. This is a
  property of THIS archive, not a general rule: for baseline >= 04.00 products
  from sources that have not applied the offset, subtract it before the ratio.
- NDVI = (B08 - B04) / (B08 + B04), float32; masked pixels -> nodata (-9999).

Writes: data/tiles/ndvi_<date>_<tile>.tif + data/tiles/processing_log.json
"""
import json
import os
import time
import numpy as np
import rasterio
from rasterio.warp import transform_bounds, reproject, Resampling
from rasterio.windows import from_bounds, transform as window_transform

from claim_config import AOI as CLAIM_AOI, DATES

# Project root resolved from this script's location (portable; no hardcoded user paths).
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = f"{BASE}/data"
TILES = f"{DATA}/tiles"
os.makedirs(TILES, exist_ok=True)

AOI = CLAIM_AOI["bbox_wgs84"]  # W,S,E,N EPSG:4326
KEEP_SCL = {2, 4, 5, 6, 7}
NODATA = -9999.0

with open(f"{DATA}/stac_manifest.json") as f:
    manifest = json.load(f)
assert {r["date"] for r in manifest} == set(DATES), \
    "stac_manifest.json dates differ from claim.json: run fetch_manifest.py"

aoi_utm = transform_bounds("EPSG:4326", "EPSG:32643", *AOI)


def process_tile(rec, date, tile, out_path):
    """Process one tile; raises on failure so the caller can retry."""
    RAW = f"{BASE}/data/raw"
    b04p = f"{RAW}/{date}_{tile}_B04.tif"
    b08p = f"{RAW}/{date}_{tile}_B08.tif"
    sclp = f"{RAW}/{date}_{tile}_SCL.tif"
    with rasterio.open(b04p) as b04, \
         rasterio.open(b08p) as b08, \
         rasterio.open(sclp) as scl:

        assert b04.crs.to_epsg() == 32643 and b08.crs.to_epsg() == 32643, "unexpected tile CRS"
        assert b04.transform == b08.transform and b04.shape == b08.shape, "B04/B08 grid mismatch"
        t10, t20 = b04.transform, scl.transform
        aligned = (abs(t20.a - 2 * t10.a) < 1e-9 and abs(t20.e - 2 * t10.e) < 1e-9
                   and abs(t20.c - t10.c) < 1e-6 and abs(t20.f - t10.f) < 1e-6)

        tb = b04.bounds
        ix = [max(aoi_utm[0], tb.left), max(aoi_utm[1], tb.bottom),
              min(aoi_utm[2], tb.right), min(aoi_utm[3], tb.top)]
        if ix[0] >= ix[2] or ix[1] >= ix[3]:
            return {"skipped": True}

        win = from_bounds(*ix, transform=b04.transform).round_offsets().round_lengths()
        red = b04.read(1, window=win).astype(np.float32)
        nir = b08.read(1, window=win).astype(np.float32)

        # Exact SCL alignment: reproject the native 20 m SCL band onto the
        # EXACT 10 m B04/B08 window grid (shape + transform from the window).
        # Resampling.nearest is mandatory: SCL is categorical.
        h10, w10 = red.shape
        win10_transform = window_transform(win, b04.transform)
        scl10 = np.empty((h10, w10), dtype=np.uint8)
        reproject(
            rasterio.band(scl, 1),
            scl10,
            src_transform=scl.transform,
            src_crs=scl.crs,
            dst_transform=win10_transform,
            dst_crs=b04.crs,
            resampling=Resampling.nearest,
        )
        s = scl10

        # Sentinel-2 L2A band NoData is DN 0: require real observations in BOTH
        # bands, not just an acceptable SCL class (see module docstring).
        band_valid = (red > 0) & (nir > 0)
        valid = np.isin(s, list(KEEP_SCL)) & band_valid
        denom = nir + red
        with np.errstate(divide="ignore", invalid="ignore"):
            ndvi = np.where(denom > 0, (nir - red) / denom, np.nan)
        ndvi[~valid] = np.nan
        assert np.nanmin(ndvi) >= -1.0 - 1e-6 and np.nanmax(ndvi) <= 1.0 + 1e-6, "NDVI out of range"
        # With both bands > 0, NDVI cannot reach the degenerate +/-1 endpoints
        # that a zero band would produce.
        assert np.nanmax(np.abs(ndvi)) < 1.0, "degenerate NDVI (+/-1) survived the NoData mask"

        prof = b04.profile.copy()
        prof.update({"driver": "GTiff", "dtype": "float32", "count": 1,
                     "nodata": NODATA, "compress": "deflate",
                     "transform": rasterio.windows.transform(win, b04.transform),
                     "width": w10, "height": h10, "tiled": True})
        with rasterio.open(out_path, "w", **prof) as dst:
            dst.write(np.where(np.isnan(ndvi), NODATA, ndvi).astype(np.float32), 1)

        return {"id": rec["id"], "date": date, "tile": tile,
                "scl_aligned_2x": bool(aligned),
                "window_px": [h10, w10],
                "scl_kept_pct": round(float(100 * np.isin(s, list(KEEP_SCL)).mean()), 2),
                "band_nodata_dropped_px": int((~band_valid).sum()),
                "valid_kept_pct": round(float(100 * valid.mean()), 2),
                "ndvi_mean": round(float(np.nanmean(ndvi)), 4),
                "ndvi_min": round(float(np.nanmin(ndvi)), 4),
                "ndvi_max": round(float(np.nanmax(ndvi)), 4)}


log, errors = [], []
for rec in manifest:
    date = rec["date"]
    tile = rec["mgrs_tile"].replace("MGRS-", "")
    out_path = f"{TILES}/ndvi_{date}_{tile}.tif"
    if os.path.exists(out_path):
        print(f"{date} {tile}: already done, skipping")
        continue
    ok = False
    for attempt in range(5):
        try:
            entry = process_tile(rec, date, tile, out_path)
            if not entry.get("skipped"):
                log.append(entry)
                print(f"{date} {tile}: {entry['window_px']} "
                      f"kept={entry['scl_kept_pct']}% NDVI mean={entry['ndvi_mean']} "
                      f"[{entry['ndvi_min']},{entry['ndvi_max']}]")
            else:
                print(f"{date} {tile}: no AOI overlap, skipped")
            ok = True
            break
        except Exception as e:
            print(f"{date} {tile}: attempt {attempt + 1} failed ({type(e).__name__}); retrying...")
            time.sleep(5 * (attempt + 1))
    if not ok:
        errors.append({"id": rec["id"], "error": "5 attempts failed"})
        print(f"{date} {tile}: FAILED after 5 attempts")

with open(f"{TILES}/processing_log.json", "w") as f:
    json.dump({"tiles": log, "errors": errors}, f, indent=2)
print(f"done: {len(log)} tiles processed, {len(errors)} failed")
