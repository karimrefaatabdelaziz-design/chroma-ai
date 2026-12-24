# CHROMA AI

**Trust the Science. Not the Monitor.**

CHROMA AI is an open-source, image-data-first color intelligence engine. It measures pixels, reports its assumptions, and explains every diagnostic recommendation. It is a technical assistant for grading decisions, not a substitute for a calibrated viewing environment or a promise of display accuracy.

## First version

The v0.1 engine reads a still image, assumes its RGB values are sRGB, and reports relative luminance statistics, clipping fractions, RGB channel statistics, a gray-world white-balance estimate, D65 XYZ/Lab measurements, a broad skin-color proxy, spatial Lab variation, and an explainable bounded exposure suggestion.

Skin-colored pixels are a color-range proxy, not person recognition or a reliable skin mask. Gray-world balance depends on scene content. Neither result is ground truth.

## Install and run

```bash
python -m venv .venv
pip install -e ".[dev]"
chroma analyze path/to/image.jpg --output report.json
pytest
```

Input is never modified. The first release analyzes still images; video workflows can extract frames with FFmpeg and analyze them independently, retaining the original media.

## Color and measurement contract

The input encoding must be declared correctly. sRGB is implemented; other color spaces and embedded ICC transforms are not yet supported. Luminance is relative linear-light Y, not scene-referred absolute cd/m2. Clipping thresholds and the exposure target are documented heuristics, not universal grading standards. Estimates and recommendations carry explanatory text and must not be treated as facts. Pixel analysis cannot guarantee accurate physical display reproduction.

## Development

See CONTRIBUTING.md, ROADMAP.md, and docs/color-science.md. Tests use tiny synthetic images and require no sample footage.

## License

MIT.
