# Color science and interpretation

## Scope

Version 0.1 accepts 8-bit or 16-bit RGB images decoded by Pillow and interprets normalized channel values as sRGB code values. It does not apply camera log transforms or read ICC profiles. Supply an image already in sRGB for meaningful numeric interpretation.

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
