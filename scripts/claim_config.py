"""Shared settings for the pipeline scripts, read from claim.json."""
import json
import os
from datetime import date

# Claim folder: the repository root by default (the wheat sample), or another folder
# holding its own claim.json, e.g. CLAIM_DIR=examples/flood-aug-2025
BASE = os.path.abspath(os.environ.get("CLAIM_DIR")
                       or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

with open(f"{BASE}/claim.json", encoding="utf-8") as f:
    CLAIM = json.load(f)

PRE = CLAIM["pre_event_date"]
POST = CLAIM["post_event_date"]
DATES = [PRE, POST]
DISTRICT = CLAIM["district"]
AOI = CLAIM["area_of_interest"]
BOUNDARY = f"{BASE}/{AOI['boundary_file']}"

RASTER_NAMES = {
    PRE: f"ndvi_{PRE}_{DISTRICT.lower()}.tif",
    POST: f"ndvi_{POST}_{DISTRICT.lower()}.tif",
    "diff": f"ndvi_diff_{POST}_minus_{PRE}.tif",
}


def long_date(iso):
    """'2025-03-27' -> '27 March 2025'."""
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%B %Y}"


def month_name(iso):
    """'2025-03-27' -> 'March'."""
    return f"{date.fromisoformat(iso):%B}"


def month_year(yyyy_mm):
    """'2025-06' -> 'June 2025'."""
    return f"{date.fromisoformat(yyyy_mm + '-01'):%B %Y}"


def input_raster_dir():
    """Where to READ the NDVI rasters from.

    They are generated artifacts and are not stored in git. By default this is
    outputs/rasters/ (written by mosaic_ndvi.py). Set NDVI_RASTER_DIR to reuse
    rasters that already exist elsewhere, for example in the Sentinel-2 project.
    """
    return os.environ.get("NDVI_RASTER_DIR", f"{BASE}/outputs/rasters")
