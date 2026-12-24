# Color science and interpretation

## Scope

Version 0.1 decodes images to 8-bit RGB with Pillow and interprets normalized channel values as sRGB code values. It does not preserve higher-bit-depth precision, apply camera log transforms, or read ICC profiles. Supply an image already in sRGB for meaningful numeric interpretation.

## Transfer and luminance

sRGB code values are decoded with the IEC 61966-2-1 piecewise EOTF. Linear RGB is converted to relative D65 XYZ using the standard sRGB matrix. Relative luminance is Y, on a 0–1 scale. Percentiles are descriptive summaries, not exposure targets. Fractions above 0.99 and below 0.01 are operational clipping indicators, not proof of sensor or codec clipping.

## White balance

The estimate compares mean linear R and B with mean linear G and reports the diagonal gains that would equalize those means. It is a gray-world estimate and can be badly biased by colored scenes, lighting, or composition. It is not a measured illuminant or a prescribed correction.

## Skin proxy

The current broad encoded-RGB rule identifies candidate warm, orange-brown pixels. Its percentage is only a proxy. It does not identify people, distinguish skin from objects, or judge whether skin is aesthetically or technically correct. Human-selected masks and a validated color-space workflow are future work.

## Consistency

The image is split into a regular grid. For each patch, mean Lab is computed; mean pairwise distance is approximated by the RMS distance from the global patch mean. This describes spatial color variation, not whether variation is desirable. It is sensitive to scene content and patch size.

## Recommendations

Exposure suggestion is `log2(target / measured_median_Y)` with a target median Y of 0.18 and is clamped to ±2 stops. This is a neutral starting-point heuristic, not a standards-compliant exposure prescription. The JSON includes the target, measured value, resulting stops, and explanation. No recommendation changes source pixels.

## v0.2 LUT and validation contract

`chroma lut` creates a text `.cube` 3D LUT with an explicit sRGB input/output domain. The current transform decodes sRGB, applies a specified linear-light exposure multiplier and optional diagonal RGB multipliers, re-encodes sRGB, then hard-clips to the legal domain. The exposure and channel multipliers are technical controls; the LUT is not a creative look, camera normalization, or camera input transform. The JSON metadata and comments record settings and clipping policy. The operation never edits source media.

This LUT is valid only when the application feeds it sRGB code values. Do not apply it directly to camera RAW, log footage, DaVinci Wide Gamut, ACES, or another encoding. No camera-specific IDT, log curve, gamut mapping, RAW decode, highlight reconstruction, or scene-referred exposure pipeline is shipped yet. Hard clipping is measurable and reported as a limitation; it is not a perceptual gamut mapper.

`chroma validate` samples a `.cube` using trilinear interpolation, converts output and matched reference sRGB patches to CIELAB D65, then reports CIEDE2000 (kL=kC=kH=1) and CIE76. The reference CSV must contain `id,input_r,input_g,input_b,reference_r,reference_g,reference_b` with normalized sRGB triples. Patch identity, color-space encoding, and reference conditions must match. Delta E summarizes the supplied patch comparison only. It does not establish RAW/LOG correctness or display accuracy without traceable measured reference data and controlled viewing conditions.

The implementation is checked against published [Sharma, Wu, and Dalal CIEDE2000 supplementary pairs](https://hajim.rochester.edu/ece/sites/gsharma/ciede2000/) and the [CIEDE2000 standard](https://www.cie.co.at/publications/colorimetry-part-6-ciede2000-colour-difference-formula-1), plus a small synthetic RGB patch fixture. The fixture is a deterministic software test, not a photographed or instrument-measured chart. A physical color-chart claim requires camera, illuminant, chart batch, capture, and reference-measurement provenance.
