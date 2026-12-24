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


## v0.3 scene-linear intelligence contract

`analyze_scene_linear` accepts only finite floating HxWx3 scene-linear sRGB D65 data. A PNG/JPEG screenshot is display-referred; applying the sRGB EOTF to it does not recover scene-linear camera data. A RAW/log decoder and input transform must have run before this API. Negative transformed RGB values are preserved. Relative Y statistics describe the resulting working values; they are not absolute scene radiance measurements. Sensor/codec clipping is reported as unknown unless decoder-level evidence is provided.

The decision engine never chooses exposure from the image median alone. Without a user-marked known gray anchor it abstains and returns 0 EV. With an anchor, it computes `log2(target_Y / median_anchor_Y)` and clamps to ±4 EV. The default target of 0.18 is only valid when the selected mask is a correctly exposed 18% gray reference under the declared transform. Confidence is a heuristic support/consistency score, not a probability.

White balance uses median linear RGB ratios in a user-marked neutral mask. The optional automatic candidate detector is based on low CIELAB chroma and a luminance range; this can confuse gray objects with true neutral references and is capped at low confidence. It is an estimate and cannot verify illuminant or camera characterization. Gains are bounded to [0.5, 2.0] and their geometric mean is normalized before application.

`fit_reference_grade` fits technical exposure and diagonal gains from at least three matched, caller-declared neutral sRGB reference patches. Colored reference patches are then summarized by the current ΔE validation path. Patch IDs, camera transform, chart capture, and reference provenance remain caller responsibilities. Lower ΔE for the supplied patches does not prove a correct camera IDT or physical display accuracy.

## Color management library boundary

The optional `chroma-ai[ocio]` extra uses OpenColorIO to execute explicitly named transforms from a user-selected configuration and records its cache ID. It does not auto-detect camera metadata or bake a display/view transform. ACES reference and CG configurations can be supplied by the official OCIO ACES config project. DaVinci Wide Gamut/Intermediate and any camera space are supported only when the selected trusted config contains the exact tested named transforms. Rec.709 output and camera-log input must not be conflated. The initial scene analyzer's working space remains linear sRGB D65.

CHROMA's validated scalar metrics remain small local implementations checked against published references. For broader colorimetry or additional observers/illuminants, prefer the established Colour (colour-science) library rather than adding unverified formulas. See [OpenColorIO's processor API](https://opencolorio.readthedocs.io/en/stable/api/processors.html), [the OCIO ACES configs](https://opencolorio.readthedocs.io/projects/config-aces/en/main/), and [Colour Science](https://www.colour-science.org/).
