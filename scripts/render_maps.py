"""Render final publication maps: March NDVI, June NDVI, June-minus-March difference.

Writes outputs/maps/ndvi_<pre>.png, ndvi_<post>.png, ndvi_difference.png
Each map: title, diverging/sequential colormap, colorbar with units, CRS note,
district boundary, data attribution. Interpretive note states categories are
not crop-validated and change is not yield.
"""
import os
import textwrap

import numpy as np
import rasterio
import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from claim_config import (BOUNDARY, DISTRICT, POST, PRE, RASTER_NAMES, long_date,
                          month_year)

# Project root resolved from this script's location (portable; no hardcoded user paths).
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAST = f"{BASE}/outputs/rasters"
MAPS = f"{BASE}/outputs/maps"
NODATA = -9999.0

ATTR = "Sentinel-2 L2A (Copernicus) | District boundary: GADM 4.1 L3"

boundary = gpd.read_file(BOUNDARY).to_crs("EPSG:32643")


def make_map(raster_path, title, cmap, vmin, vmax, cbar_label, note, out_path,
             bad_color="#d9d9d9"):
    with rasterio.open(raster_path) as src:
        a = src.read(1).astype(np.float32)
        # downsample x4 for display (10 m -> 40 m, keeps detail, fast render)
        a_ds = a[::4, ::4]
        b = src.bounds
        # matplotlib's imshow(extent=...) wants (left, right, bottom, top).
        # rasterio's BoundingBox is (left, bottom, right, top) -- passing it
        # straight through swaps bottom and right and puts the raster at the
        # wrong coordinates entirely.
        extent = (b.left, b.right, b.bottom, b.top)
    masked = np.ma.masked_equal(a_ds, NODATA)
    cmap = plt.get_cmap(cmap).copy()
    cmap.set_bad(bad_color)

    fig, ax = plt.subplots(figsize=(10, 8))
    im = ax.imshow(masked, cmap=cmap, vmin=vmin, vmax=vmax,
                   extent=extent, interpolation="nearest")
    # Regression guard for the extent-ordering bug. A mere overlap test is not
    # enough: the mis-ordered tuple still "overlaps" the district, it just
    # stretches the raster ~33x. Check the drawn extent spans match the raster's
    # own spans, and that the district fills a sane fraction of the frame.
    bx0, by0, bx1, by1 = boundary.total_bounds
    ex_w, ex_h = extent[1] - extent[0], extent[3] - extent[2]
    assert abs(ex_w - (b.right - b.left)) < 1e-6 and \
        abs(ex_h - (b.top - b.bottom)) < 1e-6, (
        "imshow extent %s does not match the raster's own width/height "
        "(%.1f x %.1f) -- extent must be (left, right, bottom, top), not "
        "rasterio's (left, bottom, right, top)"
        % (extent, b.right - b.left, b.top - b.bottom))
    assert (bx1 - bx0) / ex_w > 0.5 and (by1 - by0) / ex_h > 0.5, (
        "district occupies %.1f%% x %.1f%% of the drawn extent -- the raster is "
        "almost certainly plotted at the wrong scale"
        % (100 * (bx1 - bx0) / ex_w, 100 * (by1 - by0) / ex_h))
    boundary.plot(ax=ax, facecolor="none", edgecolor="black", linewidth=0.8)
    ax.set_title(title, fontsize=14, fontweight="bold", pad=10)
    ax.set_xlabel("Easting (m, EPSG:32643)")
    ax.set_ylabel("Northing (m, EPSG:32643)")
    cbar = fig.colorbar(im, ax=ax, shrink=0.75)
    cbar.set_label(cbar_label)
    # Footer layout: the note is wrapped to a known number of lines rather than
    # relying on matplotlib's wrap=True, whose rendered height is not knowable
    # in advance. The attribution is then placed above the note block, so the
    # two occupy disjoint bands and cannot overlap however long the note is.
    note_lines = textwrap.wrap(note, width=115)
    line_h = 0.022                        # figure fraction per 8 pt line
    note_bottom = 0.018
    note_top = note_bottom + line_h * len(note_lines)
    fig.text(0.02, note_bottom, "\n".join(note_lines), fontsize=8,
             color="#333333", va="bottom", ha="left")
    fig.text(0.98, note_top + 0.006, ATTR, fontsize=7, color="#555555",
             va="bottom", ha="right")
    fig.subplots_adjust(bottom=0.10 + line_h * len(note_lines))
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("wrote", out_path)


make_map(
    f"{RAST}/{RASTER_NAMES[PRE]}",
    f"NDVI — {DISTRICT} District, {long_date(PRE)} (Sentinel-2)",
    "YlGn", -1.0, 1.0, "NDVI (unitless)",
    "Classes: <0.20 bare/very low, 0.20-0.40 low, 0.40-0.60 moderate, "
    "0.60-0.80 high, >=0.80 very high. Categories are transparent interpretive "
    "classes, not crop-validated thresholds. Masked: clouds/shadows/invalid SCL.",
    f"{MAPS}/ndvi_{PRE}.png",
)

make_map(
    f"{RAST}/{RASTER_NAMES[POST]}",
    f"NDVI — {DISTRICT} District, {long_date(POST)} (Sentinel-2)",
    "YlGn", -1.0, 1.0, "NDVI (unitless)",
    "Classes: <0.20 bare/very low, 0.20-0.40 low, 0.40-0.60 moderate, "
    "0.60-0.80 high, >=0.80 very high. Categories are transparent interpretive "
    "classes, not crop-validated thresholds. Masked: clouds/shadows/invalid SCL.",
    f"{MAPS}/ndvi_{POST}.png",
)

make_map(
    f"{RAST}/{RASTER_NAMES['diff']}",
    f"NDVI change — {DISTRICT} District, {month_year(POST[:7])} minus {month_year(PRE[:7])}",
    "RdYlGn", -1.0, 1.0, "ΔNDVI (unitless)",
    "Positive = NDVI increased, negative = NDVI decreased. NDVI change is not "
    "yield or productivity change. Pixels valid on both dates only; masked "
    "pixels excluded.",
    f"{MAPS}/ndvi_difference.png",
)
