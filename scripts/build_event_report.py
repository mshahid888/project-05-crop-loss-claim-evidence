"""Build the evidence report for a dated event claim (the August 2025 flood example).

Claim details come from <claim folder>/claim.json. Recomputes the numbers from the
NDVI GeoTIFFs, checks them against the saved statistics, then writes
outputs/statistics/event_indicators.json and outputs/claim_evidence_report.html.

The verdict and limitation are human-written for the flood example, after looking
at its results. The script refuses to write them if the numbers stop supporting them.

Run:  CLAIM_DIR=examples/flood-aug-2025 python scripts/build_event_report.py
"""
import base64
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import rasterio

from claim_config import (BASE, CLAIM, DISTRICT, POST, PRE, RASTER_NAMES, input_raster_dir,
                          long_date, month_name, month_year)

OUT = Path(BASE) / "outputs"
STAT = OUT / "statistics"
EVENT = CLAIM.get("event_date")
if not (CLAIM.get("is_sample") and EVENT):
    sys.exit("Needs an illustrative claim with an event_date (set CLAIM_DIR).")
DAYS_AFTER = (date.fromisoformat(POST) - date.fromisoformat(EVENT)).days


def read(key):
    with rasterio.open(Path(input_raster_dir()) / RASTER_NAMES[key]) as src:
        return src.read(1)


pre_a, post_a, diff_a = read(PRE), read(POST), read("diff")
NODATA = -9999.0
both = (pre_a != NODATA) & (post_a != NODATA)
diff = diff_a[diff_a != NODATA]
KM2_PER_PIXEL = 1e-4  # 10 m x 10 m

numbers = {"dates": {}}
for day, a in ((PRE, pre_a), (POST, post_a)):
    v = a[a != NODATA]
    numbers["dates"][day] = {
        "n_valid": int(v.size),
        "mean_ndvi": round(float(v.mean(dtype=np.float64)), 4),
        "high_veg_pct": round(float(100 * (v >= 0.60).mean()), 2),
        "ndvi_below_0_km2": round(float((v < 0).sum() * KM2_PER_PIXEL), 1),
    }
numbers["change"] = {
    "n_valid": int(diff.size),
    "decreased_pct": round(float(100 * (diff < -0.05).mean()), 2),
    "increased_pct": round(float(100 * (diff > 0.05).mean()), 2),
    "newly_below_0_km2": round(float((both & (pre_a >= 0) & (post_a < 0)).sum()
                                     * KM2_PER_PIXEL), 1),
}

summary = json.loads((STAT / "summary.json").read_text())
for day in (PRE, POST):
    got, saved = numbers["dates"][day], summary["dates"][day]
    assert got["n_valid"] == saved["n_valid"], f"valid pixels differ for {day}"
    assert abs(got["mean_ndvi"] - saved["mean"]) < 2e-4, f"mean differs for {day}"
assert abs(numbers["change"]["decreased_pct"] - summary["difference"]["pct_negative"]) < 0.011
assert abs(numbers["change"]["increased_pct"] - summary["difference"]["pct_positive"]) < 0.011

pre, post, change = numbers["dates"][PRE], numbers["dates"][POST], numbers["change"]
if not (post["mean_ndvi"] > pre["mean_ndvi"] and change["decreased_pct"] > 0):
    sys.exit("The numbers no longer support the written verdict; re-assess it.")

VERDICT = (f"Satellite evidence shows no district-wide vegetation decrease: mean NDVI rose between "
           f"{long_date(PRE)} and {long_date(POST)}. Some areas did lose vegetation, but district-wide "
           f"data cannot confirm or reject the claimed flood damage to rice or maize.")
LIMITATION = (f"The satellite data shows where NDVI changed but does not prove the cause, and the first "
              f"clear image ({long_date(POST)}) is {DAYS_AFTER} days after the {long_date(EVENT)} event, "
              f"when flood water may already have receded.")

(STAT / "event_indicators.json").write_text(json.dumps(
    {**numbers, "verdict": VERDICT, "limitation": LIMITATION}, indent=2) + "\n")

selection = json.loads((Path(BASE) / "data" / "scene_selection.json").read_text())
scene_rows = "".join(
    f"<tr><td>{long_date(r['date'])}{' (used)' if r['date'] in (PRE, POST) else ''}</td>"
    f"<td>{r['district_clear_pct']:.1f}%</td><td>{r['district_cloud_shadow_pct']:.1f}%</td>"
    f"<td>{r['district_nodata_pct']:.1f}%</td></tr>"
    for r in selection["candidates"])


def img(name, alt):
    data = base64.b64encode((OUT / "maps" / name).read_bytes()).decode()
    return f'<img src="data:image/png;base64,{data}" alt="{alt}">'


html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Crop-loss claim — flood, {month_year(CLAIM["claimed_period"])} (DEMO)</title>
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
<div class="demo">DEMO — real reported flood, illustrative claim (no real claimant or policy)</div>

<section class="box">
  <h2 style="margin-top:0">Claim summary (illustrative)</h2>
  <dl>
    <dt>Crop</dt><dd>{CLAIM["crop"].capitalize()}</dd>
    <dt>Place</dt><dd>{CLAIM["place"]}</dd>
    <dt>Claimed</dt><dd>{CLAIM["claimed_event"]}</dd>
    <dt>Event</dt><dd>{CLAIM["event"]}</dd>
    <dt>Event date</dt><dd>{long_date(EVENT)}</dd>
    <dt>Pre-event image</dt><dd>{long_date(PRE)} (target {long_date(CLAIM["target_pre_date"])})</dd>
    <dt>Post-event image</dt><dd>{long_date(POST)} (target {long_date(CLAIM["target_post_date"])})</dd>
  </dl>
</section>

<h2>Maps</h2>
<div class="pair">
  <figure><figcaption>Before — {long_date(PRE)}</figcaption>{img(f"ndvi_{PRE}.png", f"NDVI map of {DISTRICT} district, {long_date(PRE)}")}</figure>
  <figure><figcaption>After — {long_date(POST)}</figcaption>{img(f"ndvi_{POST}.png", f"NDVI map of {DISTRICT} district, {long_date(POST)}")}</figure>
</div>
<figure class="diff"><figcaption>Difference — {month_name(POST)} minus {month_name(PRE)}</figcaption>{img("ndvi_difference.png", "Map of NDVI change")}</figure>
<p class="small">Visual reading, not a measurement: patches of decrease are concentrated along parts of the
district's north-western edge, near the Ravi.</p>

<h2>Key numbers</h2>
<table>
  <tr><th>Measure</th><th>{long_date(PRE)}</th><th>{long_date(POST)}</th></tr>
  <tr><td>Mean NDVI</td><td>{pre["mean_ndvi"]:.3f}</td><td>{post["mean_ndvi"]:.3f}</td></tr>
  <tr><td>High vegetation share (NDVI 0.60 or higher)</td><td>{pre["high_veg_pct"]:.2f}%</td><td>{post["high_veg_pct"]:.2f}%</td></tr>
  <tr><td>Area with NDVI below 0 (rough water indicator)</td><td>{pre["ndvi_below_0_km2"]:.1f} km²</td><td>{post["ndvi_below_0_km2"]:.1f} km²</td></tr>
  <tr><td>Share where NDVI fell by more than 0.05</td><td colspan="2">{change["decreased_pct"]:.2f}%</td></tr>
  <tr><td>Share where NDVI rose by more than 0.05</td><td colspan="2">{change["increased_pct"]:.2f}%</td></tr>
  <tr><td>Area newly below 0 on the later date</td><td colspan="2">{change["newly_below_0_km2"]:.1f} km²</td></tr>
</table>
<p class="small">Whole district, all land cover; no field boundary, no rice or maize mask, no ground validation.
NDVI below 0 is not a validated flood map. Valid pixels compared: {change["n_valid"]:,} (10 m).</p>

<h2>Image dates checked</h2>
<table>
  <tr><th>Date</th><th>Clear over district</th><th>Cloud or shadow</th><th>Not covered</th></tr>
  {scene_rows}
</table>

<section class="box verdict">
  <h2 style="margin-top:0">Verdict (demo)</h2>
  <p><strong>{VERDICT}</strong></p>
  <p><em>Limitation:</em> {LIMITATION}</p>
</section>

<footer class="small">Demo only. Data: Sentinel-2, Copernicus. Method: NDVI change detection. Event sources: Dawn
(<a href="https://www.dawn.com/news/1937712">28 Aug 2025</a>,
<a href="https://www.dawn.com/news/1938241">30 Aug 2025</a>,
<a href="https://www.dawn.com/news/1939820">5 Sep 2025</a>).</footer>
</main>
</body>
</html>
"""

(OUT / "claim_evidence_report.html").write_text(html, encoding="utf-8")
print(json.dumps(numbers, indent=2))
print("VERDICT:", VERDICT)
print("LIMITATION:", LIMITATION)
