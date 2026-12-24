"""Command-line interface."""
import argparse
import json
from pathlib import Path
from .analysis import analyze
from .io import load_rgb
from .lut import GradeSettings, generate_lut, read_cube, write_cube
from .recommendations import recommend
from .validation import validate_patches


def main() -> None:
    parser = argparse.ArgumentParser(prog="chroma", description="Measure image color properties without modifying the input.")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("analyze", help="analyze one still image")
    p.add_argument("image", type=Path)
    p.add_argument("--color-space", default="srgb")
    p.add_argument("--output", type=Path)
    l = sub.add_parser("lut", help="generate an editable sRGB .cube 3D LUT")
    l.add_argument("output", type=Path)
    l.add_argument("--size", type=int, default=33)
    l.add_argument("--exposure-stops", type=float, default=0.0)
    l.add_argument("--red-gain", type=float, default=1.0)
    l.add_argument("--green-gain", type=float, default=1.0)
    l.add_argument("--blue-gain", type=float, default=1.0)
    v = sub.add_parser("validate", help="compare generated LUT output to matched reference sRGB patches")
    v.add_argument("lut", type=Path, help="3D .cube LUT to validate")
    v.add_argument("--csv", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "analyze":
        report = analyze(load_rgb(str(args.image)), args.color_space)
        report["recommendations"] = recommend(report)
        rendered = json.dumps(report, indent=2, sort_keys=True)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(rendered + "\n", encoding="utf-8")
        else:
            print(rendered)
    elif args.command == "lut":
        settings = GradeSettings(args.exposure_stops, args.red_gain, args.green_gain, args.blue_gain)
        metadata = write_cube(args.output, settings, args.size)
        print(json.dumps(metadata, indent=2, sort_keys=True))
    else:
        import csv
        table = read_cube(args.lut)
        with args.csv.open(newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        required = ("id", "input_r", "input_g", "input_b", "reference_r", "reference_g", "reference_b")
        if not rows or any(column not in rows[0] for column in required):
            raise ValueError("CSV requires columns: " + ",".join(required))
        source = [[float(row[f"input_{c}"]) for c in "rgb"] for row in rows]
        reference = [[float(row[f"reference_{c}"]) for c in "rgb"] for row in rows]
        report = validate_patches(source, reference, table, [row["id"] for row in rows])
        print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
