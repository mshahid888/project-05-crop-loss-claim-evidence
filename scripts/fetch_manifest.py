"""Fetch STAC manifest for the Sentinel-2 scenes and district polygon in claim.json.

NOTE: running this overwrites the committed data/ files with a fresh query.

Writes:
  data/stac_manifest.json      - items, properties, asset hrefs (red/nir/scl)
  data/sahiwal_boundary.geojson - GADM 4.1 L3 Sahiwal polygon
"""
import json
import os
import urllib.request
import zipfile
import io
from pystac_client import Client

from claim_config import AOI, BASE, BOUNDARY, CLAIM, DATES

AOI_BBOX = AOI["bbox_wgs84"]
DATA = os.path.join(BASE, "data")
os.makedirs(DATA, exist_ok=True)

client = Client.open("https://earth-search.aws.element84.com/v1")

def search(dt):
    s = client.search(
        collections=["sentinel-2-l2a"],
        bbox=AOI_BBOX,
        datetime=dt,
        query={"eo:cloud_cover": {"lt": CLAIM.get("max_scene_cloud", 5)}},
        limit=30,
    )
    return list(s.items())

items = []
for day in DATES:
    items.extend(search(f"{day}T00:00:00Z/{day}T23:59:59Z"))

# Keep one item per MGRS tile per date (prefer 06:00 S2A/S2B pass, drop stray orbit)
best = {}
for it in items:
    p = it.properties
    tile = p.get("grid:code", "")
    day = p["datetime"][:10]
    key = (day, tile)
    cur = best.get(key)
    # prefer the ~06:00 acquisition (main orbit); keep first if tie
    if cur is None or abs(int(p["datetime"][11:13]) - 6) < abs(int(cur.properties["datetime"][11:13]) - 6):
        best[key] = it

records = []
for (day, tile), it in sorted(best.items()):
    p = it.properties
    assets = it.assets
    def href(*names):
        for n in names:
            if n in assets:
                return assets[n].href
        return None
    records.append({
        "id": it.id,
        "date": day,
        "datetime": p["datetime"],
        "platform": p.get("platform"),
        "instruments": p.get("instruments"),
        "processing_level": "L2A",
        "mgrs_tile": tile,
        "cloud_cover": p.get("eo:cloud_cover"),
        "crs": p.get("proj:epsg"),
        "assets": {
            "B04_red_10m": href("red", "B04"),
            "B08_nir_10m": href("nir", "B08"),
            "SCL_20m": href("scl", "SCL"),
        },
    })

with open(f"{DATA}/stac_manifest.json", "w") as f:
    json.dump(records, f, indent=2)

print(f"{len(records)} items selected")
for r in records:
    ok = all(r["assets"].values())
    print(r["date"], r["mgrs_tile"], r["platform"], "cloud", r["cloud_cover"],
          "| assets complete:", ok, "| id:", r["id"])

if os.path.exists(BOUNDARY):
    print("boundary exists, kept:", os.path.basename(BOUNDARY))
else:
    # --- District boundary from GADM 4.1 level 3 ---
    url = "https://geodata.ucdavis.edu/gadm/gadm4.1/json/gadm41_PAK_3.json.zip"
    print("downloading GADM...")
    zdata = urllib.request.urlopen(url, timeout=120).read()
    z = zipfile.ZipFile(io.BytesIO(zdata))
    name = [n for n in z.namelist() if n.endswith(".json")][0]
    gj = json.load(z.open(name))
    feat = [f for f in gj["features"]
            if f["properties"].get("NAME_3") == AOI["gadm_name_3"]
            and f["properties"].get("NAME_2") == AOI["gadm_name_2"]][0]
    out = {"type": "FeatureCollection", "features": [feat],
           "crs": {"type": "name", "properties": {"name": "EPSG:4326"}}}
    with open(BOUNDARY, "w") as f:
        json.dump(out, f)
    print("boundary saved:", feat["properties"]["GID_3"])
