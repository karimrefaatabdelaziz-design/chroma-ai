# Sample workflows

## Synthetic still image

Use a generated or self-authored sRGB image to keep examples redistributable. This minimal Python snippet creates a simple ramp fixture:

```python
from PIL import Image

pixels = []
for y in range(128):
    row = []
    for x in range(192):
        row.append((x * 255 // 191, y * 255 // 127, 96))
    pixels.append(row)
image = Image.new("RGB", (192, 128))
image.putdata([p for row in pixels for p in row])
image.save("synthetic.png")
```

Then run `chroma analyze synthetic.png --output report.json`. The JSON stores measurements and recommendations separately.

## Video frame sampling

Keep the original video untouched. With FFmpeg installed, extract one frame per second to a new directory, then analyze the frames:

```bash
mkdir -p frames reports
ffmpeg -i input.mov -vf fps=1 frames/frame-%05d.png
for f in frames/*.png; do chroma analyze "$f" --output "reports/$(basename "${f%.*}").json"; done
```

This is a frame-sampling workflow, not a video color-management pipeline. Confirm that extracted frames are in the declared sRGB space; camera log footage needs an explicit, validated input transform before analysis. Temporal metrics and scene-cut handling are planned for a later release.
