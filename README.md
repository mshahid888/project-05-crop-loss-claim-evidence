# Crop-Loss Claim Evidence from Sentinel-2 NDVI Change — Sahiwal District, Pakistan

> **SAMPLE CLAIM — demonstration only.** The claim in `claim.json` is invented.
> It is not a real claim, claimant, policy or insurer.

What can free satellite imagery say about a crop-loss claim, and what can it not
say? This project takes a sample wheat claim, compares Sentinel-2 NDVI
(vegetation greenness) before and after the claimed event, and writes a one-page
evidence report with an explicit verdict and limitation.

## The sample claim (`claim.json`)

| Field | Value |
|-------|-------|
| Crop | Wheat |
| Place | Sahiwal district, Punjab, Pakistan |
| Claimed | Crop loss / vegetation damage, June 2025 |
| Event | Not specified |
| Pre-event image | 27 March 2025 (Sentinel-2A) |
| Post-event image | 8 June 2025 (Sentinel-2B) |

## Verdict

**Satellite evidence shows a large district-wide vegetation decrease. This is also expected from normal harvest, so it cannot confirm or reject the claimed loss.**

*Limitation:* The satellite data shows the decrease but does not prove the cause (harvest and damage look similar in NDVI).

## Second example: a real flood (August 2025)

[`examples/flood-aug-2025/`](examples/flood-aug-2025/) applies the same pipeline to
an illustrative rice / maize claim on the reported Ravi river flood (event date
28 August 2025), using images from 7 August and 16 September 2025. District-wide
NDVI rose, so it cannot confirm or reject the claim either. Sources:
Dawn [28 Aug](https://www.dawn.com/news/1937712),
[30 Aug](https://www.dawn.com/news/1938241),
[5 Sep 2025](https://www.dawn.com/news/1939820/02m-acre-land-025m-residents-hit-by-ravi-sutlej-in-three-sahiwal-dists).

The numbers and scope notes below describe the first (wheat) sample.

## Honest scope

- **District-wide data.** Every number describes the whole of Sahiwal district,
  including water and non-farm land.
- **No field boundary.** The claimant's parcel is not known or analysed.
- **No wheat mask.** High NDVI means vegetation, not necessarily wheat.
- **Harvest is a confound.** The two dates bracket the Rabi (winter crop) harvest
  window, so a large NDVI drop is expected even with no damage.
- **Sample claim only.** Nothing here was assessed for a real person or insurer.
- **No ground validation.** No field visit, yield record or ground truth was used.
- **Two dates, two satellites.** This is not a time series, and no harmonisation
  between Sentinel-2A and Sentinel-2B was applied.

## Results

| Measure | 27 March 2025 | 8 June 2025 |
|---------|---------------|-------------|
| Mean NDVI | 0.514 | 0.310 |
| High vegetation share (NDVI 0.60 or higher) | 44.08% | 7.24% |

- **68.19%** of the area fell by more than 0.05 NDVI.
- 33,398,938 valid pixels on 27 March (the June and difference rasters have 4
  fewer); district area 3,339.89 km².
- Scene cloud cover 0.0004–0.0122%.

A note on 7.24%: it is computed directly from the June raster.
`outputs/statistics/class_distribution.json` stores the "high" and "very high"
classes separately, each rounded to two decimals, and adding those gives 7.23%.

The full report is [`outputs/claim_evidence_report.html`](outputs/claim_evidence_report.html)
(download it and open it in a browser; GitHub shows only its source).

![NDVI change, June 2025 minus March 2025](outputs/maps/ndvi_difference.png)

| 27 March 2025 | 8 June 2025 |
|---|---|
| ![NDVI, 27 March 2025](outputs/maps/ndvi_2025-03-27.png) | ![NDVI, 8 June 2025](outputs/maps/ndvi_2025-06-08.png) |

## Method

1. **Data:** Sentinel-2 Level-2A, bands B04 (red) and B08 (near-infrared) at
   10 m, plus the SCL scene classification layer at 20 m. Scenes are listed in
   `data/stac_manifest.json` (Earth Search STAC API, AWS `sentinel-cogs`).
2. **Masking:** keep SCL classes 2, 4, 5, 6 and 7, and require B04 > 0 and
   B08 > 0 (0 is the band NoData value). SCL is resampled to 10 m with
   nearest-neighbour only.
3. **NDVI** = (B08 − B04) / (B08 + B04), per tile and date. This archive publishes
   reflectance with the BOA offset already applied; other sources may not.
4. **Mosaic and clip** to the GADM 4.1 district polygon in EPSG:32643.
5. **Change** = June NDVI minus March NDVI. A fall of more than 0.05 counts as a
   decrease.
6. **Report:** recompute the key numbers, check them against the saved
   statistics, and write the HTML. The verdict is written by a person, not
   produced by a model.

## Repository layout

```
claim.json                  sample claim: crop, place, dates, area of interest
data/                       district polygon and scene manifest
scripts/                    pipeline and report generator
notebooks/                  01_claim_evidence_verification.ipynb
outputs/statistics/         summary.json, class_distribution.json
outputs/maps/               three PNG maps
outputs/claim_evidence_report.html
examples/flood-aug-2025/    second example: its own claim, data and outputs
```

The three NDVI GeoTIFFs (~350 MB) are **not** in this repository. They are
generated artifacts: `scripts/mosaic_ndvi.py` writes them to `outputs/rasters/`.
The raw band files (~3.8 GB) are not stored either.

## Reproduce

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/download_raw.py        # ~3.8 GB, from data/stac_manifest.json
python scripts/validate_raw.py        # full-read check of every file
python scripts/process_ndvi.py        # per-tile NDVI
python scripts/mosaic_ndvi.py         # mosaics, clip, difference, summary.json
python scripts/class_distribution.py  # class and change distributions
python scripts/render_maps.py         # the three PNG maps
python scripts/build_report.py        # the HTML report
```

`scripts/chunked_download.py` is a resumable alternative to `download_raw.py`.
`scripts/fetch_manifest.py` is only needed after changing dates or area in
`claim.json`; it overwrites the files in `data/`.

If you already have the three rasters, skip the pipeline and point at them:

```bash
NDVI_RASTER_DIR=/path/to/rasters python scripts/build_report.py
```

Open the notebook to recompute the statistics from the rasters and assert that
they match the saved values (it honours `NDVI_RASTER_DIR` too).

## What a real claim assessment would need

Not built here:

- the insured field's boundary and a crop-type mask;
- images from just before and just after the reported damage date;
- a time series, to separate harvest from sudden damage;
- comparison with neighbouring fields and earlier seasons;
- weather records and ground truth.

## Background and stack

The NDVI pipeline is adapted from my earlier Sentinel-2 vegetation monitoring
project for the same district and dates. This repository adds the claim file, the
evidence report and the claim-focused verification.

Python 3.12 · rasterio · geopandas · pystac-client · numpy · matplotlib.
Only Sentinel-2 NDVI was built: no Sentinel-1, deep learning, QGIS or Google
Earth Engine work is part of this project.

## Attribution

Contains modified Copernicus Sentinel data (2025), processed by the author.
District boundary: GADM 4.1 (`NAME_3 = Sahiwal`, `GID_3 = PAK.7.6.5_1`), free
for academic and non-commercial use. See `LICENSE`.

Author: Muhammad Shahid Nawaz ([@mshahid888](https://github.com/mshahid888))
