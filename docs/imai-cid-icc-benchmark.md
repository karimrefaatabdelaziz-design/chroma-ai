# Imai CID:ICC real-image chart benchmark

## Scope

This benchmark measures automatic ColorChecker Mini chart localization and 24-patch extraction on the 43 JPEG photographs in DataverseNO version 1 of CID:ICC. It does not measure camera color accuracy. The JPEGs are processed image outputs; the dataset does not provide the measured patch reference values or camera pipeline information needed for an absolute CIEDE2000 colorimetric validation.

## Dataset provenance and local integrity

- Dataset: [Colourlab Image Database: Imai's ColorCheckers (CID:ICC)](https://doi.org/10.18710/K7ZFM5), DataverseNO version 1.
- Rights: DataverseNO's live API reports SPDX `CC0-1.0`.
- Citation: Garcia Capel, L. E., & Hardeberg, J. Y. (2014). *Colourlab Image Database: Imai's ColorCheckers (CID:ICC)* [Dataset]. The 22nd Color and Imaging Conference (CIC), IS&T. https://doi.org/10.18710/K7ZFM5.
- Related paper: Garcia Capel, L. E., & Hardeberg, J. Y. (2014). “Automatic Color Reference Target Detection.” *Color and Imaging Conference*, 22(1), 119–124. https://doi.org/10.2352/CIC.2014.22.1.art00020.
- Archive: 257,406,537 bytes; Dataverse MD5 `d68a6fa909c61608c1e50aa2eb233a59`; local archive SHA-256 `b0000e2b4376c7d895e5662825d577b78ebf5442d41e0b94ebd9325ea3bacc7d`.
- Extracted image count: 43 JPEG files. SHA-256 for each image and image dimensions are in the local ignored `datasets/acquired/imai-cid-icc/image-lock.json`.
- Dataset images, lockfiles, overlays, and per-image reports are under `datasets/acquired/`, which Git ignores. No dataset images or derived overlays are published in this repository.

The acquisition utility checks the live license identifier, public file status, file size, MD5, safe archive paths, and expected image count. See [`tools/acquire_imai_cid_icc.py`](../tools/acquire_imai_cid_icc.py) and [`tools/benchmark_colorchecker_detection.py`](../tools/benchmark_colorchecker_detection.py).

## Method

The benchmark runs OpenCV contrib MCC `CCheckerDetector` with `MCC24` on the full decoded JPEG RGB image. The detector receives an 8-bit preview copy; source pixels are then sampled with CHROMA's perspective mapping and central-patch median/MAD rejection. The declared clip ceiling is 255, so a sample is marked clipped if any channel is at the JPEG maximum code value. JPEG maxima are not proof of sensor clipping.

“Detection success” means OpenCV returned a four-corner candidate. “24-patch extraction success” means the existing sampler completed all 24 patch cells. Those results are separate. A returned quadrilateral can still be wrong or unusable; detection success alone does not establish correct patch identity. The numbered overlay and manual orientation check are used to review patch order.

## Results

Run locally on 2026-12-24 with OpenCV 4.14.0 and the 43 original JPEG files:

| Measure | Result |
| --- | ---: |
| Images in dataset | 43 |
| Detector returned a candidate quadrilateral | 36 / 43 (83.72%) |
| Detector returned no candidate | 7 / 43 (16.28%) |
| All 24 patch cells sampled successfully | 31 / 43 (72.09%) |
| Candidate detected, but 24-patch sampling failed | 5 / 43 |
| Manual corner reviewed subset | 4 images |
| Manually reviewed patch-array orientation | 4 / 4 |

Among 31 fully sampled images (4,464 patch cells; 107,136 interior sample locations):

| Sample outcome | Count |
| --- | ---: |
| Retained after outlier filtering | 94,397 |
| Rejected as clipped at code 255 | 1,662 |
| Rejected as MAD outliers | 11,077 |
| Total rejected | 12,739 |

Rejected-sample totals above only cover completed 24-patch extractions. The sampler currently aborts on the first patch with too few valid samples, so it does not report partial rejection counts for the five failed images.

### Manual geometry review

Four source images were manually reviewed from enlarged source-only crops. The annotation definition is the outside boundary of the 6-by-4 colored patch matrix, excluding the surrounding card frame. Corners were independently recorded in image coordinates and compared to the automatic corner set using minimum one-to-one assignment, so the metric does not depend on cyclic start point. Approximate manual annotation uncertainty is recorded as ±8 px; these values are a small review subset, not a full-dataset ground-truth annotation set.

| Image | Mean corner error | Maximum corner error | Mean error / image diagonal |
| --- | ---: | ---: | ---: |
| Australia Blue Mountains | 3.30 px | 4.89 px | 0.00072 |
| Belgium Brussels | 16.61 px | 21.70 px | 0.00246 |
| Brazil Rio de Janeiro | 7.49 px | 13.65 px | 0.00164 |
| Canada Montreal | 3.93 px | 7.73 px | 0.00086 |
| Mean across four image-level means | 7.83 px | — | — |
| P95 of four image-level means | 15.24 px | — | — |

The Belgium annotation error exceeds the stated manual point uncertainty, so this four-image check does not support a precise global geometric-accuracy claim. All four reviewed images showed the 6-by-4 patch order in the expected orientation. The remaining 39 images have not had patch order independently reviewed.

## Failure observations

The detector returned no candidate on: Australia Royal National Park, Norway Oslo, Peru Machu Picchu, Spain Granada, USA Alaska Glacier Bay, USA Alaska Juneau, and USA Taos Pueblo. Visual inspection indicates several targets are small in the frame; these results should be treated as detector misses, not removed from the denominator.

The detector returned corners but full sampling failed on: Brazil Rio de Janeiro (orange patch had too few usable samples), Canada Montreal (white patch), France Paris Notre-Dame (degenerate corner quadrilateral), Japan Nikko (yellow patch), and Norway Nærøyfjord (white patch). No manual corner substitution was used in the headline success rates.

Visual overlays for all 36 detected candidates and the full per-image JSON are local only under `datasets/acquired/imai-cid-icc/overlays/` and `detection-report.json`. They show the detector output and 1–24 patch numbering; they are not color-corrected “before/after” images.

## Interpretation and limits

- These results validate a real-image detection/extraction workflow on this 43-image dataset only. They are not an estimate for all cameras, chart sizes, illuminants, or image pipelines.
- Patch numbering follows the Classic 24 6-by-4 grid. Manual orientation was checked on four images only; automatic patch identity across the other images remains unverified.
- JPEG clipping counts refer to maximum encoded sample values, not sensor saturation.
- No chart color reference values were used, and no Delta E, white balance accuracy, exposure accuracy, or correction improvement is reported.
- The manual subset is small and includes approximate annotations; it is useful as an error check, not a robust independent geometric benchmark.
- GitHub Actions runs automated software regression tests without the ignored dataset. They do not rerun this real-image benchmark.

## Reproduction

```bash
python tools/acquire_imai_cid_icc.py
python tools/prepare_real_dataset.py --dataset imai-cid-icc \
  --source-dir datasets/acquired/imai-cid-icc/SampleScenesWithColorChecker \
  --image-count 43 \
  --output datasets/acquired/imai-cid-icc/image-lock.json
python tools/benchmark_colorchecker_detection.py \
  datasets/acquired/imai-cid-icc/SampleScenesWithColorChecker \
  --expected-count 43 \
  --manual-corners datasets/acquired/imai-cid-icc/manual-review.json \
  --output datasets/acquired/imai-cid-icc/detection-report.json \
  --overlays datasets/acquired/imai-cid-icc/overlays
```

## Precision Engineering: annotation and fixed split

The original 43-image result above is the frozen baseline. It is preserved locally as `baseline-v1.json` with the original overlays and remains the baseline for every comparison. The new sampler can continue across patch failures and report failure counts for each of the 24 patch IDs; rerunning it does not change the historical baseline figures.

Reanalysis with partial per-patch accounting still gives 36/43 detector candidates and 31/43 complete 24-patch extractions. Of the 36 candidates, one quadrilateral is geometrically degenerate and 35 reach patch sampling (840 patch attempts). Seven individual patch attempts fail:

| Patch ID | Failed image count |
| --- | ---: |
| `moderate_red` | 1 |
| `orange` | 1 |
| `white` | 3 |
| `yellow` | 2 |
| All other patch IDs | 0 |

Across those 840 valid-geometry patch attempts (120,960 interior sample locations), the latest diagnostic recorded 103,900 retained values, 4,831 code-255 clipped values, 12,211 MAD outliers, and 18 available values not retained because an insufficient-sample patch could not produce an estimate. These accounting totals include four partially sampled images, so they are not directly comparable to the earlier totals limited to 31 complete images.

Before detector tuning, a label-independent, hash-ranked split was created and committed as [`datasets/imai-cid-icc-split-v1.json`](../datasets/imai-cid-icc-split-v1.json): 30 development images and 13 held-out images. The file hashes make accidental dataset-version drift visible. The split must not be changed after annotations or detector outcomes are examined. Candidate work is development-only; held-out scoring is deferred until the protocol and detector choice are frozen.

Generate the local contact sheet and 43-image pending annotation template:

```bash
python tools/build_colorchecker_review.py \
  datasets/acquired/imai-cid-icc/SampleScenesWithColorChecker \
  datasets/acquired/imai-cid-icc/overlays \
  datasets/acquired/imai-cid-icc/review --expected-count 43
```

Open `tools/manual_colorchecker_annotator.html` in a local browser, choose the source image folder and detector-overlay folder, then import `manual-annotations-template.json`. The contact sheet shows all original photos beside any detector overlay and includes stable image identifiers. The annotation canvas accepts clicks only on the original. Record four patch-matrix boundary corners in canonical patch order (1, 6, 24, 19), chart orientation, an uncertainty estimate, a reviewer ID, and a note. Mark each of the 24 patch identities individually after visually checking them. Mark absent and ambiguous cases explicitly. Export JSON after review; the browser does not send or upload image data.

The benchmark report contains baseline detection and extraction outcomes. A new evaluator (`tools/evaluate_chart_annotations.py`) withholds whole-dataset precision/recall and geometry claims until each of the 43 entries is verified present/absent. A present label requires four finite corners, an orientation, uncertainty, reviewer ID, and all 24 individually checked patch IDs. It reports corner errors in pixels and normalized by image diagonal, patch ordering, and complete 24-patch extraction. Pending or ambiguous entries reduce annotation coverage and are not silently counted as misses.

**Ground truth is not complete yet:** the generated template currently has 43 pending entries. The earlier four approximate corner notes are not substituted for the new reviewed annotations. Accordingly, precision, recall, complete-set geometric error, and held-out accuracy are not reported. No detector tuning has been performed against this split. The seven baseline detector misses and five incomplete extractions remain enumerated above; the new sampler now records per-patch failures instead of aborting the whole image at the first failed patch.

## Separate colorimetric validation track

The [Karaimer–Brown Colorimetric Camera Dataset](https://karaimer.github.io/camera-color/) is described as paired camera-specific raw-RGB and calibrated linear ProPhoto RGB images, but the official project page does not state a data license. CHROMA has not downloaded it. See the [permission request draft](karaimer-brown-permission-request.md). Until the authors confirm rights and reference conditions, no colorimetric accuracy benchmark will be run with that dataset.
