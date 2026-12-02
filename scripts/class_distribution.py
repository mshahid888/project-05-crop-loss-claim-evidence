"""Compute NDVI class distribution + difference distribution from final rasters.

Classes (transparent interpretive categories, not crop-validated thresholds):
  <0.20 bare / very low vegetation
  0.20-0.40 low
  0.40-0.60 moderate
  0.60-0.80 high
  >=0.80 very high
Difference bands use the project's stable threshold |d|<=0.05.
Writes outputs/statistics/class_distribution.json
"""
import json
import os
import numpy as np
import rasterio

from claim_config import DATES, RASTER_NAMES

# Project root resolved from this script's location (portable; no hardcoded user paths).
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAST = f"{BASE}/outputs/rasters"
STAT = f"{BASE}/outputs/statistics"
NODATA = -9999.0

CLASSES = [
    ("bare_very_low", None, 0.20),
    ("low", 0.20, 0.40),
    ("moderate", 0.40, 0.60),
    ("high", 0.60, 0.80),
    ("very_high", 0.80, None),
]

out = {"ndvi_classes": {}, "difference_distribution": {}}

for date in DATES:
    with rasterio.open(f"{RAST}/{RASTER_NAMES[date]}") as src:
        a = src.read(1).astype(np.float32)
    v = a[a != NODATA]
    n = v.size
    dist = {}
    for name, lo, hi in CLASSES:
        if lo is None:
            m = v < hi
        elif hi is None:
            m = v >= lo
        else:
            m = (v >= lo) & (v < hi)
        dist[name] = round(float(100 * m.sum() / n), 2)
    out["ndvi_classes"][date] = {
        "n_valid": int(n),
        "classes": dist,
        "sum_pct": round(sum(dist.values()), 2),
    }
    print(date, dist)

with rasterio.open(f"{RAST}/{RASTER_NAMES['diff']}") as src:
    d = src.read(1).astype(np.float32)
dv = d[d != NODATA]
out["difference_distribution"] = {
    "n_valid": int(dv.size),
    "stable_threshold": 0.05,
    "pct_decrease_gt_0.05": round(float(100 * (dv < -0.05).mean()), 2),
    "pct_stable_le_0.05": round(float(100 * (np.abs(dv) <= 0.05).mean()), 2),
    "pct_increase_gt_0.05": round(float(100 * (dv > 0.05).mean()), 2),
    "percentiles": {
        p: round(float(np.percentile(dv, p)), 4) for p in [1, 5, 25, 50, 75, 95, 99]
    },
}
print(out["difference_distribution"])

with open(f"{STAT}/class_distribution.json", "w") as f:
    json.dump(out, f, indent=2)
print("wrote", f"{STAT}/class_distribution.json")
