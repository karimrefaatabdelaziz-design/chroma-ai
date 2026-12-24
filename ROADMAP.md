# Roadmap

## Shipped in v0.1

- [x] Still-image analysis with explicit sRGB assumptions.
- [x] Luminance, clipping, channel, white-balance, skin-proxy, and spatial consistency metrics.
- [x] Explainable bounded exposure suggestion and JSON CLI.
- [x] Synthetic tests and non-destructive workflow documentation.

## Shipped in v0.2 — LUT and objective patch validation

- [x] Deterministic editable `.cube` generation for declared sRGB input/output.
- [x] Explicit linear-light exposure and channel gain controls with hard-clipping disclosure.
- [x] `.cube` reader and trilinear sampling for validation.
- [x] CIEDE2000 / CIE76 patch summaries and published CIEDE2000 reference-pair tests.
- [x] Synthetic controlled patch fixture; no physical chart accuracy claim.

## Shipped in v0.3 — first intelligence layer

- [x] Audited capability map and documented layered architecture proposal.
- [x] Scene-linear D65 luminance, dynamic-range, saturation, and neutral-candidate measurements.
- [x] Exposure decision abstains without a marked known gray anchor; explicit confidence basis.
- [x] Neutral-patch white-balance estimate with conservative candidate confidence.
- [x] Decision record can produce the existing non-destructive sRGB technical LUT.
- [x] Matched neutral reference-patch technical fit and objective colored-patch validation.
- [x] Optional OpenColorIO named-transform adapter records configuration identity.
- [x] CLI end-to-end scene analysis, technical decision, LUT generation, and optional matched-patch validation report.
- [x] Regression coverage for exposure, white balance, confidence, invalid input, reference matching, and CLI artifacts.

## Current milestone — Real-World Color Validation foundations (Phase 1 and Phase 2)

- [x] Audit source availability, processing variants, citation requirements, and visible license status for Gehler, Shi/Funt, and X-Rite/Colour Science chart data.
- [x] Keep third-party payloads out of Git and add a local SHA-256 dataset inventory workflow.
- [x] Detect ColorChecker Classic 24 with OpenCV MCC or accept annotated chart corners.
- [x] Extract central patch interiors with clipping/outlier rejection and per-patch quality counts.
- [x] Report declared-condition XYZ/Lab CIEDE2000, chromaticity, neutral balance, and neutral tonal response.
- [x] Support before/after evaluation of a precomputed LUT with declared fit IDs excluded from evaluation, plus a non-destructive visual comparison.
- [x] Verify and acquire the CC0 Imai CID:ICC archive locally; verify official MD5 and record archive/image SHA-256 plus metadata without committing payloads.
- [x] Benchmark automatic detection and 24-cell extraction across all 43 real JPEG photographs; preserve per-image outcomes and local overlays.
- [x] Add a local contact sheet and offline annotation UI for all 43 photos, with original and detector overlays separated, four-corner marking, orientation, 24 ID checks, uncertainty, and reproducible JSON export.
- [x] Freeze a label-independent 30-development / 13-held-out split by image SHA-256 before detector tuning.
- [ ] Complete independent human annotations for all 43 photos; template is pending and the earlier four approximate points do not count as complete ground truth.
- [ ] Report precision/recall, corner localization distributions, patch order, and extraction rate only after the annotation set is resolved.
- [ ] Tune candidate detection strategies on development labels, then run the held-out evaluation once after protocol freeze.
- [ ] Establish author-approved access and documented reference conditions for Karaimer–Brown Colorimetric Camera data before colorimetric validation.
- [ ] Measure actual colorimetric accuracy against suitable measured reference values using camera-aware transforms and independent held-out samples.

## v0.4 — dependable inputs and camera transforms

- [ ] ICC profile inspection and validated transforms, including Display P3.
- [ ] Rec. 709 / Rec. 2020 transfer functions and explicit limited/full-range video decoding.
- [ ] More robust neutral-patch white balance and uncertainty reporting.
- [ ] Temporal consistency over extracted video frames, with scene-cut detection.
- [ ] Reference chart workflow and reproducible benchmark images.

## v0.5 — grading assistance

- [ ] Skin-region analysis with user-confirmed masks and hue-line deviation.
- [ ] Gamut mapping and vectorscope / waveform summaries.
- [ ] Recommendation profiles by delivery specification, each citing its thresholds.
- [ ] Sidecar proposal format with before/after predicted measurements; never overwrite source.

## Later

- [ ] Optional learned scene understanding, kept separate from measured data and gated by confidence.
- [ ] DaVinci Resolve integration through a documented, versioned interchange layer.
- [ ] GUI, batch processing, GPU acceleration, and validated video pipeline.

RAW/LOG decode, bundled camera-specific transforms, ACES/DaVinci Wide Gamut presets, Rec.709 video range handling, scene-referred processing beyond linear sRGB, perceptual gamut mapping, shot matching, and physical chart capture validation remain unimplemented. The OCIO adapter can execute transforms from an external config but does not certify the config's provenance or correctness. Each feature needs authoritative transform data and camera/reference test material before it can be called supported.

## Release gates

Every new metric needs a definition, units, assumptions, synthetic or reference tests, and known failure cases. Color-space support requires published transform validation. Resolve integration must be reversible and preserve source media. No release may claim physical display accuracy from pixel analysis alone.
