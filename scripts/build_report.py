"""Build the DEMO crop-loss claim evidence report as one self-contained HTML file.

Claim details come from claim.json. Recomputes the key numbers from the NDVI
GeoTIFFs, checks them against outputs/statistics/, then writes
outputs/claim_evidence_report.html. Stops on any missing file or mismatch.

The verdict wording is a fixed, human-written assessment, not a model output. It
was written for this sample claim: re-write it before using other dates or places.

Run:  python scripts/build_report.py [--out PATH]
      NDVI_RASTER_DIR=/path/to/rasters python scripts/build_report.py
"""
import argparse
import base64
import json
import sys
from pathlib import Path

import numpy as np
import rasterio

from claim_config import (BASE, CLAIM, DISTRICT, POST, PRE, RASTER_NAMES, input_raster_dir,
                          long_date, month_name, month_year)

OUT = Path(BASE) / "outputs"

parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
parser.add_argument("--out", type=Path, default=OUT / "claim_evidence_report.html")
args = parser.parse_args()

if not CLAIM.get("is_sample"):
    sys.exit("This report template is for SAMPLE claims only (claim.json is_sample).")

RASTERS = {key: Path(input_raster_dir()) / name for key, name in RASTER_NAMES.items()}
MAPS = {
    PRE: OUT / "maps" / f"ndvi_{PRE}.png",
    POST: OUT / "maps" / f"ndvi_{POST}.png",
    "diff": OUT / "maps" / "ndvi_difference.png",
}
SUMMARY = OUT / "statistics" / "summary.json"
CLASSES = OUT / "statistics" / "class_distribution.json"

missing = [str(p) for p in [*RASTERS.values(), *MAPS.values(), SUMMARY, CLASSES] if not p.is_file()]
if missing:
    sys.exit("MISSING FILES:\n" + "\n".join(missing))


def valid_pixels(path):
    with rasterio.open(path) as src:
        a = src.read(1)
        return a[a != src.nodata]


def pct(mask):
    return float(100 * mask.mean())


computed = {}
for date in (PRE, POST):
    v = valid_pixels(RASTERS[date])
    computed[date] = {
        "n": int(v.size),
        "mean": float(v.mean(dtype=np.float64)),
        "high": pct(v >= 0.60),
    }
d = valid_pixels(RASTERS["diff"])
computed["diff"] = {
    "n": int(d.size),
    "decreased": pct(d < -0.05),   # project's definition of "decrease"
    "below_zero": pct(d < 0),
}

# Cross-check against the saved statistics.
summary = json.loads(SUMMARY.read_text())
checks = []


def check(name, got, saved, tol):
    ok = abs(got - saved) <= tol
    checks.append(ok)
    print(f"{'OK  ' if ok else 'FAIL'} {name}: computed {got:.4f} | saved {saved}")


for date in (PRE, POST):
    check(f"mean NDVI {date}", computed[date]["mean"], summary["dates"][date]["mean"], 1e-4)
    check(f"valid pixels {date}", computed[date]["n"], summary["dates"][date]["n_valid"], 0)
check("share decreased (< -0.05)", computed["diff"]["decreased"],
      summary["difference"]["pct_negative"], 0.005)
# summary.json has no high-vegetation share, so it comes from class_distribution.json
classes = json.loads(CLASSES.read_text())["ndvi_classes"]
for date in (PRE, POST):
    c = classes[date]["classes"]
    # two values rounded to 2 dp are summed, so allow 0.01
    check(f"high vegetation share {date}", computed[date]["high"],
          c["high"] + c["very_high"], 0.0101)
print(f"share with any decrease (< 0): {computed['diff']['below_zero']:.2f}%")
if not all(checks):
    sys.exit("Cross-check failed; report not written.")
if computed[POST]["mean"] >= computed[PRE]["mean"]:
    sys.exit("No vegetation decrease, so the fixed verdict does not apply.")


def img(key, alt):
    data = base64.b64encode(MAPS[key].read_bytes()).decode()
    return f'<img src="data:image/png;base64,{data}" alt="{alt}">'


mar, jun, diff = computed[PRE], computed[POST], computed["diff"]

html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Crop-loss claim — satellite evidence (DEMO)</title>
<style>
  body {{ font: 16px/1.5 -apple-system, "Segoe UI", Helvetica, Arial, sans-serif;
         color: #1d2420; background: #fff; margin: 0; padding: 24px; }}
  main {{ max-width: 1100px; margin: 0 auto; }}
  h1 {{ font-size: 28px; margin: 0 0 8px; }}
  h2 {{ font-size: 19px; margin: 28px 0 10px; }}
  .demo {{ display: inline-block; background: #fff1c2; border: 1px solid #b98900;
          padding: 4px 10px; font-weight: 600; border-radius: 4px; }}
  .box {{ border: 1px solid #c9d1cc; border-radius: 6px; padding: 14px 18px; margin-top: 18px; }}
  dl {{ display: grid; grid-template-columns: max-content 1fr; gap: 4px 18px; margin: 0; }}
  dt {{ font-weight: 600; }} dd {{ margin: 0; }}
  .pair {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }}
  figure {{ margin: 0; }} img {{ width: 100%; height: auto; display: block; }}
  figcaption {{ font-weight: 600; text-align: center; }}
  .diff {{ max-width: 760px; margin: 18px auto 0; }}
  table {{ border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }}
  th, td {{ border-bottom: 1px solid #d5dcd7; padding: 7px 10px; text-align: right; }}
  th:first-child, td:first-child {{ text-align: left; }}
  .small {{ font-size: 13px; color: #4d5a52; }}
  .verdict {{ border: 2px solid #9a4a12; background: #fdf3ea; }}
  .verdict p {{ margin: 4px 0; }}
  footer {{ border-top: 1px solid #c9d1cc; margin-top: 28px; padding-top: 10px; }}
  @media (max-width: 700px) {{ .pair {{ grid-template-columns: 1fr; }} }}
</style>
</head>
<body>
<main>
<h1>Crop-loss claim — satellite evidence (DEMO)</h1>
<div class="demo">DEMO — sample claim details, not a real claim</div>

<section class="box">
  <h2 style="margin-top:0">Claim summary (sample)</h2>
  <dl>
    <dt>Crop</dt><dd>{CLAIM["crop"].capitalize()}</dd>
    <dt>Place</dt><dd>{CLAIM["place"]}</dd>
    <dt>Claimed</dt><dd>{CLAIM["claimed_event"]}, {month_year(CLAIM["claimed_period"])}</dd>
    <dt>Event</dt><dd>{CLAIM["event"].capitalize()}</dd>
    <dt>Pre-event image</dt><dd>{long_date(PRE)}</dd>
    <dt>Post-event image</dt><dd>{long_date(POST)}</dd>
  </dl>
</section>

<h2>Maps</h2>
<div class="pair">
  <figure><figcaption>Before — {long_date(PRE)}</figcaption>{img(PRE, f"NDVI map of {DISTRICT} district, {long_date(PRE)}")}</figure>
  <figure><figcaption>After — {long_date(POST)}</figcaption>{img(POST, f"NDVI map of {DISTRICT} district, {long_date(POST)}")}</figure>
</div>
<figure class="diff"><figcaption>Difference — {month_name(POST)} minus {month_name(PRE)}</figcaption>{img("diff", f"Map of NDVI change, {month_year(POST[:7])} minus {month_year(PRE[:7])}")}</figure>

<h2>Key numbers</h2>
<table>
  <tr><th>Measure</th><th>{long_date(PRE)}</th><th>{long_date(POST)}</th></tr>
  <tr><td>Mean NDVI</td><td>{mar['mean']:.3f}</td><td>{jun['mean']:.3f}</td></tr>
  <tr><td>High vegetation share (NDVI 0.60 or higher)</td><td>{mar['high']:.2f}%</td><td>{jun['high']:.2f}%</td></tr>
  <tr><td>Share of area where NDVI decreased by more than 0.05, {month_name(PRE)} to {month_name(POST)}</td><td colspan="2">{diff['decreased']:.2f}%</td></tr>
</table>
<p class="small">Whole district, all land cover including water; not limited to wheat fields or to a claimant's parcel.
Valid pixels compared: {diff['n']:,} (10 m).</p>

<section class="box verdict">
  <h2 style="margin-top:0">Verdict (demo)</h2>
  <p><strong>Satellite evidence shows a large district-wide vegetation decrease. This is also expected from normal harvest, so it cannot confirm or reject the claimed loss.</strong></p>
  <p><em>Limitation:</em> The satellite data shows the decrease but does not prove the cause (harvest and damage look similar in NDVI).</p>
</section>

<footer class="small">Demo only. Data: Sentinel-2, Copernicus. Method: NDVI change detection.</footer>
</main>
</body>
</html>
"""

args.out.parent.mkdir(parents=True, exist_ok=True)
args.out.write_text(html, encoding="utf-8")
print("wrote", args.out)
