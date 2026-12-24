# Real-World Color Validation: Phase 1 and Phase 2

## Dataset audit and rights gate

No third-party image or measurement payload is committed to this repository. The ColorChecker Original and Shi pages do not state explicit reuse licenses; the X-Rite ColorChecker Zenodo record's reviewed page did not expose an explicit license. Their public download links are not treated as permission to redistribute or bundle data. The Colour - Datasets software is BSD-3-Clause, but its data records carry separate licensing. Imai CID:ICC is the exception: its DataverseNO record explicitly identifies CC0 1.0, so its archive is acquired only into an ignored local directory. The Karaimer–Brown data page has no reuse license, so those files are not acquired.

| Dataset | Availability and content | Provenance and scientific caveats | Reviewed reuse state |
| --- | --- | --- | --- |
| Gehler et al. (2008) ColorChecker Original | 568 scenes from Canon EOS-1D and EOS-5D; camera RAW plus camera-software RGB/TIFF renderings and chart annotations are linked from the benchmark page. | The processed RGB/TIFF path is not equivalent to RAW. The benchmark records chart-derived illuminant ground truth; the chart cannot also be counted as an independent scene patch validation set without a held-out protocol. | Source page provides citation; no explicit reuse license found. Manual acquisition only after terms are checked. |
| Shi and Funt reprocessing (2010) | 568 12-bit lossless PNG camera-RGB images, coordinate/illumination data, split into multiple large archives at SFU. | Source describes linear gamma=1 camera RGB, not sRGB; black offsets are 129 for Canon 5D and 0 for Canon 1D. Its illuminant reference is computed from a selected achromatic chart patch and is not spectral ground truth for all 24 patches. | Citation requested; no explicit reuse license found. Manual acquisition only after terms are checked. |
| Colour Science Datasets record 3245895 | X-Rite ColorChecker Classic and SG measurements, before/after November 2014, hosted on Zenodo. | Chart generation/version matters. The wrapper's BSD license is separate from the underlying data's rights. Record references and spectral/measurement metadata must be inspected before treating the measurements as a traceable target. | Explicit record license was not visible in reviewed metadata; no automatic acquisition or redistribution. |
| Imai CID:ICC (Garcia Capel and Hardeberg) | 43 JPEG photographs with ColorChecker Mini targets. | Useful for real-world chart localization and patch sampling. Images are processed JPEGs and do not establish camera-independent colorimetric truth. | DataverseNO version 1 record explicitly identifies CC0 1.0. Archive and extracted images are local under ignored `datasets/acquired/imai-cid-icc/`. |
| Karaimer and Brown Colorimetric Camera Dataset | Project and Brown datasets pages describe 700 images from four DSLRs and three smartphones paired with calibrated linear ProPhoto RGB references. | Promising for colorimetric evaluation if exact encoding, conditions, correspondences, and split are confirmed. Preserve raw-RGB and reference states separately. | Official project page links data but does not state license/reuse terms. No download. A permission request draft is in [`karaimer-brown-permission-request.md`](karaimer-brown-permission-request.md). |

### Imai CID:ICC local acquisition and benchmark

The official [DataverseNO dataset record](https://doi.org/10.18710/K7ZFM5) identifies version 1, the CC0 1.0 license, 43 JPG images, its 2014 related publication, and the downloadable archive. Dataset citation: Garcia Capel, L. E., & Hardeberg, J. Y. (2014). *Colourlab Image Database: Imai's ColorCheckers (CID:ICC)* [Dataset]. The 22nd Color and Imaging Conference (CIC), IS&T. https://doi.org/10.18710/K7ZFM5. Related paper: Garcia Capel and Hardeberg, “Automatic Color Reference Target Detection,” CIC 2014, https://doi.org/10.2352/CIC.2014.22.1.art00020.

The workflow verifies the API's published archive byte count and MD5, then records SHA-256 for the ZIP and each extracted image. The benchmark command produces per-image detection/sampling results and overlays. Outputs and source photographs remain under ignored `datasets/acquired/`; only code, documentation, tests, and aggregate report text are published.

```bash
python tools/prepare_real_dataset.py --dataset imai-cid-icc \
  --source-dir datasets/acquired/imai-cid-icc/images \
  --image-count 43 --output datasets/acquired/imai-cid-icc/image-lock.json
python tools/benchmark_colorchecker_detection.py \
  datasets/acquired/imai-cid-icc/images \
  --expected-count 43 \
  --output datasets/acquired/imai-cid-icc/detection-report.json \
  --overlays datasets/acquired/imai-cid-icc/overlays
```

An optional manual-corners JSON maps dataset-relative image paths to four independently reviewed `[x, y]` points. The report computes one-to-one corner error in pixels and as a fraction of image diagonal. Annotation provenance and reviewed overlays must be retained with the local report; no manual ground truth is inferred from the detector itself.

The benchmark community also documents the 2018 RECommended reprocessing, including chart and clipped/saturated-pixel masks. It is relevant to future illuminant evaluation and should not be silently mixed with older Shi/Funt ground truth. A later benchmark must name the precise variant and citation.

### Reproducible local acquisition inventory

After a dataset owner or institution's applicable terms have been checked, acquire files from the canonical source page into an ignored local directory such as `datasets/acquired/gehler-shi/`. Then write a hash-locked inventory:

```bash
python tools/prepare_real_dataset.py --dataset gehler-shi-2010 \
  --source-dir datasets/acquired/gehler-shi \
  --output reports/gehler-shi-lock.json
```

The tool does not download or copy payloads. It records file paths relative to the chosen directory, byte counts, SHA-256 hashes, image dimensions/modes when Pillow can inspect them, source citation, and the catalog's rights status. A lockfile does not establish legal permission, data provenance, RAW decoding correctness, or chart measurement traceability. `datasets/acquired/` is ignored by Git.

## Detection and patch extraction

`chroma chart-sample` reads a three-channel image and either uses OpenCV's contrib MCC Classic 24 detector or accepts four manually annotated corners in top-left, top-right, bottom-right, bottom-left order. Install the optional `chart` extra for the detector. Detection receives a preview copy; sampling uses the original input array. The sampler perspective-maps a 6-by-4 patch grid, samples only central interiors, rejects non-finite/clipped samples when a clipping ceiling is declared, applies per-channel median/MAD outlier rejection, and reports retained/rejected counts. Patch IDs follow the standard Classic 24 layout. The separate Colour - Checker Detection project was reviewed: its BSD-3 detector core also ships an ML inference helper licensed AGPL-3.0; CHROMA uses OpenCV MCC's non-neural detection path instead of that helper.

For 12-bit PNG values stored in a wider integer type, specify the true code maximum (normally `4095`) when declaring the encoding. Do not let dtype width silently define 12-bit normalization. For RAW mosaics, LOG values, camera RGB, ICC-tagged images, unusual chart rotations, severe glare, occlusion, or a chart outside the detector's supported appearance, prepare a separately decoded/annotated input and record that procedure. The detection preview is not a camera transform.

Manual corners can be supplied with a JSON file containing four `[x, y]` pairs:

```bash
chroma chart-sample frame.png --corners chart-corners.json \
  --encoding srgb-d65 --clip-ceiling 255 --code-value-maximum 255 \
  --output samples.json
```

`chart-sample` outputs per-patch median channel values, sampling quality, detector metadata, and a neutral-patch balance/tonal diagnostic when an encoding is declared. The balance result is a diagnostic, not a measured illuminant. Tonal ordering and range describe this rendered image's six neutral chart patches; they do not directly measure sensor exposure or clipping.

## Reference comparison and CIEDE2000 conditions

Reference CSV uses `patch_id,reference_x,reference_y,reference_z`. Values must be colorimetric XYZ in the declared illuminant and observer conditions, on the same normalization convention as the reference white. For sRGB-D65/linear-sRGB-D65 samples the current CLI requires the CIE D65 white `(0.95047, 1.0, 1.08883)`. It converts both measured and reference XYZ using that same white to CIELAB and reports CIEDE2000 with `kL=kC=kH=1`, plus CIE76. This is a declared-condition comparison; it is not a claim of physical display accuracy. Do not compare untransformed camera RGB or Shi camera RGB directly to Lab values or sRGB references. For other illuminants/observers, first transform measurements to XYZ under the matching conditions with a documented colorimetric workflow; then use the XYZ comparison API.

With a precomputed sRGB-D65 correction LUT, the CLI requires `--fit-patch-ids`. Those IDs are excluded from before/after scoring; all remaining reference IDs are the evaluation set. The CLI does not fit the LUT. Record the independent fit source in the report provenance and preserve its split manifest. Supplying a fit ID is a declaration, not proof of how a LUT was made. `--preview-output` creates a side-by-side sRGB PNG (source left, LUT result right) for visual inspection; it does not alter the source and does not replace the numerical evaluation.

## What is and is not measured in this phase

Phase 2 implements chart detection/sampling, a neutral patch diagnostic, tonal measurements, and D65 reference comparison. The Imai CID:ICC detection benchmark is reported separately in [imai-cid-icc-benchmark.md](imai-cid-icc-benchmark.md). This phase does not decode camera RAW/LOG, establish a camera input transform, compute spectral/absolute radiometric truth, train a correction, or publish colorimetric accuracy results.

Imai CID:ICC is used only to benchmark real-image chart detection and extraction. Its JPEG samples do not support claims of absolute color accuracy or general camera colorimetric performance without appropriate measured references and a validated camera/rendering path. The Karaimer–Brown dataset remains unavailable to CHROMA until its authors clarify licensing and reuse terms.

## Sources

- [Color Constancy benchmark dataset index](https://www.colorconstancy.org/evaluation/datasets/index.html) — original and Shi dataset descriptions and source links.
- [Shi and Funt's Gehler reprocessing](https://www.cs.sfu.ca/~colour/data/shi_gehler/) — PNG characteristics, black-level notes, illuminant method, and citation.
- [UEA Reprocessed Gehler dataset](https://colour.cmp.uea.ac.uk/datasets/reprocessed-gerler.html) — alternative black-level-corrected rendering, processing method, supplied patch averages, and citation.
- [Colour - Datasets project](https://github.com/colour-science/colour-datasets) — package license and per-record licensing model.
- [Imai CID:ICC DataverseNO record](https://doi.org/10.18710/K7ZFM5) — dataset count, source archive, citation, and CC0 1.0 license.
- [Garcia Capel and Hardeberg, Automatic Color Reference Target Detection](https://doi.org/10.2352/CIC.2014.22.1.art00020) — dataset context and detection task.
- [Karaimer and Brown Colorimetric Camera Dataset page](https://karaimer.github.io/camera-color/) — data links and author contacts; no reuse license stated on the reviewed page.
- [Karaimer and Brown, CVPR 2018](https://doi.org/10.1109/CVPR.2018.00674) — colorimetric camera methods and dataset paper.
- [Michael S. Brown datasets page](https://www.eecs.yorku.ca/~mbrown/datasets.html) — summary of the paired camera/reference dataset.
- [X-Rite ColorChecker specifications Zenodo record](https://doi.org/10.5281/zenodo.3245895) — dataset record, version, and citation.
- [OpenCV MCC module](https://docs.opencv.org/4.12.0/dd/d19/group__mcc.html) — Classic 24 chart model and detector.
- [OpenCV chart detection tutorial](https://docs.opencv.org/4.13.0/d9/d7e/tutorial_mcc_basic_chart_detection.html) — detection behavior and chart extraction workflow.
- [OpenCV license](https://opencv.org/LICENSE/) — OpenCV 4.5 and later is Apache License 2.0.
- [Colour - Checker Detection licensing note](https://github.com/colour-science/colour-checker-detection) — BSD-3-Clause core and separately AGPL-3.0 machine-learning inference helper.
- [CIEDE2000](https://www.cie.co.at/publications/colorimetry-part-6-ciede2000-colour-difference-formula-1) — metric specification.
