# Example 2 — Ravi river flood, Sahiwal, August 2025

> **Real reported flood, illustrative claim.** The flood is documented by Dawn.
> The claim in `claim.json` is invented: no real claimant, farm, policy or insurer.

The claim is **flood damage to rice / maize**, event date **28 August 2025**.
It is not a wheat claim: wheat is harvested in April–May.

## Event sources (Dawn)

- [28 August 2025 — Widespread damage to farmland in Sahiwal](https://www.dawn.com/news/1937712):
  flooding hit hundreds of villages along the Sutlej and Ravi in Sahiwal and
  Pakpattan; rice, maize, sesame, fodder and potato crops were destroyed.
- [30 August 2025 — 70,000 acres submerged by Sutlej, Ravi in Sahiwal division](https://www.dawn.com/news/1938241):
  about 70,000 acres of agricultural and non-agricultural land submerged across
  the **division**, of which about **1,000 acres were reported for Sahiwal
  district**. The Aurangabad embankment near Chichawatni breached on a Thursday
  night.
- [5 September 2025 — 0.2m acre land, 0.25m residents hit in three Sahiwal districts](https://www.dawn.com/news/1939820/02m-acre-land-025m-residents-hit-by-ravi-sutlej-in-three-sahiwal-dists):
  about 0.2 million acres of agricultural land affected across three districts of
  the division; crop damage assessments still pending.

These are news reports at different moments; their totals are not directly
comparable and none was verified in the field here.

## Images used

| | Target | Used | Satellite | Clear over district | Tile cloud cover |
|---|---|---|---|---|---|
| Before | 20 August 2025 | **7 August 2025** | Sentinel-2B | 100.0% | 0.02–7.61% |
| After | 5 September 2025 | **16 September 2025** | Sentinel-2B | 99.9% | 0.06–6.87% |

The nearer dates were not cloud-free: 22 August was 61.7% clear over the district
and 3 September 27.3%. Some satellite passes in between covered none of the
district. All checked dates are in `data/scene_selection.json`. Tiles: 43RBP,
43RBQ, 43RCP, 43RCQ.

## Results (whole district)

| Measure | 7 August 2025 | 16 September 2025 |
|---|---|---|
| Mean NDVI | 0.401 | 0.525 |
| High vegetation share (NDVI 0.60 or higher) | 25.74% | 48.37% |
| Area with NDVI below 0 (rough water indicator) | 23.3 km² | 18.3 km² |

- NDVI fell by more than 0.05 on **24.70%** of valid pixels and rose by more than
  0.05 on **55.03%**.
- 12.3 km² was newly below 0 on 16 September. This is not a validated flood map.
- Visual reading, not a measurement: patches of decrease are concentrated along
  parts of the district's north-western edge, near the Ravi.

## Verdict

**Satellite evidence shows no district-wide vegetation decrease: mean NDVI rose between 7 August 2025 and 16 September 2025. Some areas did lose vegetation, but district-wide data cannot confirm or reject the claimed flood damage to rice or maize.**

*Limitation:* The satellite data shows where NDVI changed but does not prove the cause, and the first clear image (16 September 2025) is 19 days after the 28 August 2025 event, when flood water may already have receded.

## What this cannot show

- No field boundary, no rice or maize mask, no ground validation.
- The reported flooded area in Sahiwal district (about 1,000 acres, roughly
  4 km²) is a very small part of the 3,339.89 km² district, so district-wide
  averages are unlikely to reflect it.
- Seasonal growth of other crops raises NDVI between August and September and can
  mask local damage.
- The "before" image is three weeks before the event.
- No cloud-free optical image exists from the flood days, and only Sentinel-2 was
  used.

## Files

`outputs/claim_evidence_report.html`, `outputs/maps/`, `outputs/statistics/`
(including `event_indicators.json`), `data/stac_manifest.json`,
`data/scene_selection.json`. NDVI rasters and raw bands are not in git.

![NDVI change, September minus August 2025](outputs/maps/ndvi_difference.png)

## Reproduce (from the repository root)

```bash
export CLAIM_DIR=examples/flood-aug-2025
python scripts/chunked_download.py    # B04, B08, SCL for 8 scenes
python scripts/validate_raw.py
python scripts/process_ndvi.py
python scripts/mosaic_ndvi.py
python scripts/class_distribution.py
python scripts/render_maps.py
python scripts/build_event_report.py
```

The scene list is already committed. It came from
`python scripts/fetch_manifest.py`, and the date check from
`python scripts/check_scene_clouds.py 2025-08-07 2025-08-22 ... 2025-09-16`.
