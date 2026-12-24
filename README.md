# CHROMA AI

**Trust the Science. Not the Monitor.**

CHROMA AI is an open-source, image-data-first color intelligence engine. It measures pixels, reports its assumptions, and explains every diagnostic recommendation. It is a technical assistant for grading decisions, not a substitute for a calibrated viewing environment or a promise of display accuracy.

## Current engine

The image-analysis command reads a still image as display-referred sRGB and reports:

- Relative luminance percentiles, mean, median, and clipped highlight/shadow fractions.
- A gray-world white-balance estimate with a confidence caveat.
- Per-channel encoded and linear statistics, plus neutral-axis channel bias.
- Explicit color-space metadata and sRGB-to-XYZ D65 / Lab measurements.
- A conservative skin-colored pixel proxy and its image-area fraction.
- Highlight and shadow occupancy and their luminance percentiles.
- Spatial consistency from a fixed grid of Lab patch means and their dispersion.
- A measured exposure suggestion in stops, clearly separated from observations.

Skin-colored pixels are a color-range proxy, not person recognition or a reliable skin mask. Gray-world balance depends on scene content. Neither result is ground truth.

## Install and run

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
chroma analyze path/to/image.jpg --output report.json
pytest
```

Without `--output`, the report is printed as JSON. Input is never modified. Current image analysis is display-referred sRGB; it is not RAW/LOG analysis.

## Generate and validate an sRGB 3D LUT

```bash
chroma lut grade.cube --size 33 --exposure-stops 0.25 --red-gain 1.0 --green-gain 1.0 --blue-gain 1.0
chroma validate grade.cube --csv tests/fixtures/controlled_srgb_chart.csv
```

The LUT applies linear-light exposure and diagonal channel gains, then clips to sRGB. It is an editable technical correction LUT with reproducibility metadata, not a creative look. Do not feed RAW or LOG values to it. The validation CSV format and limitations are in [the color science notes](docs/color-science.md).

## Scene-linear intelligence

For already decoded and explicitly transformed linear-sRGB-D65 frames, the v0.3 engine measures the scene and derives exposure only when a known gray anchor is supplied. It estimates white balance from a marked neutral region or low-chroma candidate pixels; automatic candidates carry low confidence. The original frame is never changed.

```bash
chroma auto-grade scene_linear_frame.npy --working-space linear-srgb-d65 \
  --neutral-mask neutral_mask.npy --exposure-anchor-mask gray_card_mask.npy \
  --validation-csv matched_patches.csv --lut grade.cube --report grade.json
```

NumPy input is floating HxWx3 scene-linear RGB and masks are HxW boolean arrays. The optional validation CSV requires matched `id,input_r,input_g,input_b,reference_r,reference_g,reference_b` sRGB patch values. Delta E only describes those supplied pairs. The command does not decode camera RAW/LOG. For named transforms, install `pip install -e '.[ocio]'` and use the explicit OCIO adapter in `chroma_ai.ocio` with a pinned configuration.

Run `python examples/intelligence_demo.py` for a reproducible end-to-end software example. It prints the measured exposure decision, white-balance gains, generated LUT size, and patch validation summary. Its controlled synthetic fixture tests software behavior only; it is not physical footage, a measured chart, or evidence of camera or display accuracy.

## Color and measurement contract

The input encoding must be declared correctly. `srgb` is implemented; other color-space names are recorded but rejected until transforms are implemented. Embedded ICC profiles are not silently interpreted. Luminance is relative linear-light Y, not scene-referred absolute cd/m². Clipping thresholds and the exposure target are documented heuristics, not universal grading standards. Estimates and recommendations carry explanatory text and must not be treated as facts.

The tool does not infer a display's calibration, viewing environment, camera transform, transfer function, or mastering intent. Monitor-independent pixel analysis cannot guarantee accurate physical reproduction on a display.

## Architecture

`io` loads display-referred pixel arrays; `color` implements sRGB transfer and XYZ/Lab transforms; `scene` measures declared scene-linear data; `ocio` executes explicitly named transforms from a selected config; `intelligence` derives explainable technical decisions; `lut` generates and samples `.cube` tables; `validation` computes patchwise color differences. Future Resolve integration should exchange explicit color-managed metadata and non-destructive parameters rather than alter source media.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md), [the roadmap](ROADMAP.md), and [the color science notes](docs/color-science.md). Tests use tiny synthetic images and require no sample footage. Do not commit copyrighted footage; use self-created or appropriately licensed fixtures.

See the [intelligence architecture proposal](docs/intelligence-architecture.md) for the audited capabilities, layer boundaries, library choices, and validation gates.

## License

MIT. See [LICENSE](LICENSE).
