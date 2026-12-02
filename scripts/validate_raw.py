"""Validate every raw download: opens with rasterio and reads the FULL raster.

Byte-size checks alone are not enough: a file can have the exact expected
size and still contain misaligned/truncated tile data (observed 2026-09-21
on two resumed 43RCP files). This script catches that by reading every
2048-row strip of every band. Exits non-zero on the first failure so broken
files fail loudly instead of silently corrupting NDVI results.
"""
import glob
import os
import sys

import rasterio
from rasterio.windows import Window

# Project root resolved from this script's location (portable; no hardcoded user paths).
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = f"{BASE}/data/raw"

files = sorted(glob.glob(f"{RAW}/*.tif"))
assert files, "no .tif files in data/raw"
print(f"validating {len(files)} files...")

bad = []
for f in files:
    fn = os.path.basename(f)
    try:
        with rasterio.open(f) as src:
            assert src.crs is not None, "missing CRS"
            h, w = src.shape
            for r in range(0, h, 2048):
                src.read(1, window=Window(0, r, w, min(2048, h - r)))
            # band/dtype sanity
            assert src.count == 1, f"unexpected band count {src.count}"
        print(f"OK      {fn}")
    except Exception as e:  # noqa: BLE001
        print(f"CORRUPT {fn} -> {type(e).__name__}: {str(e)[:100]}")
        bad.append(fn)

if bad:
    print(f"\n{len(bad)} corrupt file(s): {bad}")
    sys.exit(1)
print("\nall raw files valid")
