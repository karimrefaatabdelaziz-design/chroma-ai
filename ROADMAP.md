# Roadmap

## Shipped in v0.1

- [x] Still-image analysis with explicit sRGB assumptions.
- [x] Luminance, clipping, channel, white-balance, skin-proxy, and spatial consistency metrics.
- [x] Explainable bounded exposure suggestion and JSON CLI.
- [x] Synthetic tests and non-destructive workflow documentation.

## v0.2 — dependable inputs

- [ ] ICC profile inspection and validated transforms, including Display P3.
- [ ] Rec. 709 / Rec. 2020 transfer functions and explicit limited/full-range video decoding.
- [ ] More robust neutral-patch white balance and uncertainty reporting.
- [ ] Temporal consistency over extracted video frames, with scene-cut detection.
- [ ] Reference chart workflow and reproducible benchmark images.

## v0.3 — grading assistance

- [ ] Skin-region analysis with user-confirmed masks and hue-line deviation.
- [ ] Gamut mapping and vectorscope / waveform summaries.
- [ ] Recommendation profiles by delivery specification, each citing its thresholds.
- [ ] Sidecar proposal format with before/after predicted measurements; never overwrite source.

## Later

- [ ] Optional learned scene understanding, kept separate from measured data and gated by confidence.
- [ ] DaVinci Resolve integration through a documented, versioned interchange layer.
- [ ] GUI, batch processing, GPU acceleration, and validated video pipeline.

## Release gates

Every new metric needs a definition, units, assumptions, synthetic or reference tests, and known failure cases. Color-space support requires published transform validation. Resolve integration must be reversible and preserve source media. No release may claim physical display accuracy from pixel analysis alone.
