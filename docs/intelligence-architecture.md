# CHROMA Intelligence Engine architecture proposal

## Audit of the current codebase

The v0.2 code already provides sRGB EOTF/OETF and D65 XYZ/Lab transforms, descriptive still-image statistics, an explainable exposure heuristic, sRGB-domain `.cube` generation, trilinear LUT sampling, and CIEDE2000/CIE76 patch comparisons. It does not decode RAW, interpret camera log, inspect ICC profiles, perform input-device transforms, operate scene-referred, find neutral patches robustly, fit a grade from references, or distinguish calibrated confidence from a heuristic score. The existing Pillow loader also reduces input to 8-bit RGB.

## Proposed pipeline

```text
media + explicit metadata
        -> decoder / camera IDT (plugin, versioned configuration)
        -> scene-linear working space (ACEScg/AP1 or another declared space)
        -> measured scene analysis + reference evidence
        -> decision engine (technical adjustments only, confidence + abstention)
        -> editable parameter record / 3D LUT
        -> optional display transform, kept separate from technical normalization
        -> matched-reference validation, only when traceable reference data exists
```

The input transform and working-space transform are separate from exposure/white-balance decisions. A viewing/output transform is separate from both. A creative look is a separate optional stage and is not part of technical normalization. All stages preserve the original media and carry a manifest with input space, config identity, parameters, software version, and output space.

## Library choices

- **OpenColorIO (OCIO)** is the transform execution layer. CHROMA should call named transforms from a user-selected, version-pinned config instead of reimplementing camera curves, ACES transforms, or log encoding. ACES has official OCIO config generation and reference workflows. Direct named color-space conversion must not silently bake a display/view transform.
- **Colour (colour-science)** is a reference implementation and broader colorimetry toolkit for conversions, observers, illuminants, and metrics when those become necessary. Keep CHROMA's narrow, tested functions only where they have a clear contract and independent reference tests.
- **ACES/OCIO configs and camera CLF/IDT data** must be cited and versioned. A camera name alone is not enough: record camera model, sensor mode, gamut, transfer function, firmware/encoding variant, config revision, and any exposure metadata.
- DaVinci Wide Gamut/Intermediate is not assumed to be present in an arbitrary OCIO config. Support it only when the selected config contains a verified transform and provenance. Rec.709 display output is not an input transform for log footage.

## Confidence and abstention

Confidence values in this milestone are operational scores, not calibrated probabilities. They describe evidence quality such as a user-marked neutral patch, candidate count, chroma spread, and clipping/invalid samples. Without a known exposure anchor, the engine must report that exposure is undetermined and return zero adjustment. It must not treat the scene median as a universal correct exposure. Automatically discovered neutral candidates are weak evidence and receive a low confidence cap.

## Incremental implementation order

1. Add a strict OCIO named-color-space adapter with config cache identity; require explicit source and scene-linear target names. Keep sRGB as the only built-in transform.
2. Add scene-linear measurements and robust neutral-candidate statistics without treating input sRGB screenshots as scene-linear footage.
3. Add automatic decisions anchored to user-marked known gray patches, with measurable parameters, confidence basis, and abstention.
4. Generate the existing reversible LUT from those decisions while preserving a separate technical-normalization manifest.
5. Validate against matched, traceable reference patches. Synthetic cases test code behavior only.

## Acceptance gates

- Unknown or missing spaces fail closed; no guessed camera transform.
- Scene analysis requires declared scene-linear values and reports source metadata.
- Recommendations are deterministic for the same input, masks, policy, and config.
- Every decision states the evidence, formula, bounds, confidence basis, and whether it abstained.
- LUT creation never modifies source media and records complete settings.
- Physical accuracy claims require measured chart provenance and controlled conditions; ΔE is only as valid as the reference data and transform chain.
