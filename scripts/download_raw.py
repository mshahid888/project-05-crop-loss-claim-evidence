"""Download the full band COGs with curl, then process them locally.

Driven by data/stac_manifest.json (written by scripts/fetch_manifest.py): one
curl per asset, with retries, for the 24 files (8 scenes x B04/B08/SCL). Files
land in data/raw/, which is git-ignored and regenerable.

Downloading whole files rather than reading windows remotely keeps the
processing step reproducible and offline-repeatable, and lets
scripts/validate_raw.py verify every byte before any analysis runs. For links
that drop long transfers, scripts/chunked_download.py reads the same manifest
and fetches each file in resumable 20 MB HTTP Range chunks.
"""
import json
import os
import subprocess

# Project root resolved from this script's location (portable; no hardcoded user paths).
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = f"{BASE}/data"
RAW = f"{DATA}/raw"
os.makedirs(RAW, exist_ok=True)

with open(f"{DATA}/stac_manifest.json") as f:
    manifest = json.load(f)

jobs = []
for rec in manifest:
    tile = rec["mgrs_tile"].replace("MGRS-", "")
    for band, key in [("B04", "B04_red_10m"), ("B08", "B08_nir_10m"), ("SCL", "SCL_20m")]:
        url = rec["assets"][key]
        dest = f"{RAW}/{rec['date']}_{tile}_{band}.tif"
        jobs.append((url, dest))

print(f"{len(jobs)} files to fetch")
for url, dest in jobs:
    if os.path.exists(dest) and os.path.getsize(dest) > 1_000_000:
        print("exists, skip:", os.path.basename(dest))
        continue
    r = subprocess.run(
        ["curl", "-sS", "--retry", "5", "--retry-all-errors", "--retry-delay", "5",
         "-C", "-", "-o", dest, url],
        capture_output=True, text=True, timeout=1800)
    if r.returncode != 0 or not os.path.exists(dest):
        print("FAILED:", dest, r.stderr[-300:])
    else:
        print(f"ok {os.path.basename(dest)} {os.path.getsize(dest)/1e6:.0f} MB")
print("all downloads attempted")
