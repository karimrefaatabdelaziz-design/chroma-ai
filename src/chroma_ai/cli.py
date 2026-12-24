"""Command-line interface."""
import argparse
import csv
import json
from pathlib import Path
import numpy as np
from .analysis import analyze
from .io import load_rgb
from .lut import GradeSettings, read_cube, write_cube
from .intelligence import decide_grade, write_decision_lut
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
    a = sub.add_parser("auto-grade", help="analyze an explicitly scene-linear .npy frame and build a technical LUT")
    a.add_argument("scene", type=Path, help="HxWx3 floating scene-linear-sRGB-D65 NumPy file; RAW/LOG decoding is external")
    a.add_argument("--working-space", required=True, choices=["linear-srgb-d65"])
    a.add_argument("--neutral-mask", type=Path, help="HxW boolean NumPy mask of a known neutral region")
    a.add_argument("--exposure-anchor-mask", type=Path, help="HxW boolean NumPy mask of a known 18-percent gray anchor")
    a.add_argument("--reference-gray-y", type=float, default=0.18)
    a.add_argument("--lut", type=Path, required=True)
    a.add_argument("--report", type=Path, required=True)
    a.add_argument("--size", type=int, default=33)
    a.add_argument("--validation-csv", type=Path,
                   help="optional matched sRGB patch CSV to validate the generated LUT")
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
    elif args.command == "validate":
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
    else:
        scene = np.load(args.scene, allow_pickle=False)
        neutral = np.load(args.neutral_mask, allow_pickle=False) if args.neutral_mask else None
        anchor = np.load(args.exposure_anchor_mask, allow_pickle=False) if args.exposure_anchor_mask else None
        decision = decide_grade(scene, neutral_mask=neutral, exposure_anchor_mask=anchor,
                                reference_gray_y=args.reference_gray_y)
        lut_metadata = write_decision_lut(str(args.lut), decision, args.size)
        decision["lut"] = lut_metadata
        if args.validation_csv:
            with args.validation_csv.open(newline="", encoding="utf-8") as stream:
                rows = list(csv.DictReader(stream))
            required = ("id", "input_r", "input_g", "input_b", "reference_r", "reference_g", "reference_b")
            if not rows or any(column not in rows[0] for column in required):
                raise ValueError("validation CSV requires columns: " + ",".join(required))
            source = [[float(row[f"input_{channel}"]) for channel in "rgb"] for row in rows]
            reference = [[float(row[f"reference_{channel}"]) for channel in "rgb"] for row in rows]
            decision["validation"] = validate_patches(source, reference, read_cube(args.lut),
                                                      [row["id"] for row in rows])
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(decision, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(json.dumps(decision, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
