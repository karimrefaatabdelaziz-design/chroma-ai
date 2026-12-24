"""Command-line interface."""
import argparse
import csv
import json
from pathlib import Path
import numpy as np
from PIL import Image
from .analysis import analyze
from .chart import compare_rgb_patches, detect_colorchecker24, extract_colorchecker24, patch_diagnostics
from .lut import apply_lut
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
    s = sub.add_parser("chart-sample", help="detect and robustly sample a ColorChecker Classic 24")
    s.add_argument("image", type=Path)
    s.add_argument("--corners", type=Path, help="JSON array of four chart corners TL,TR,BR,BL; omit to use OpenCV MCC")
    s.add_argument("--preview-ceiling", type=float, help="source-value ceiling used for detector preview only")
    s.add_argument("--clip-ceiling", type=float, help="source-value threshold; samples at/above this value are rejected")
    s.add_argument("--code-value-maximum", type=float,
                   help="source code maximum; e.g. 255 for 8-bit or 4095 for Shi 12-bit PNG values")
    s.add_argument("--encoding", choices=["unknown", "srgb-d65", "linear-srgb-d65"], default="unknown")
    s.add_argument("--output", type=Path, required=True)
    c = sub.add_parser("chart-compare", help="compare sampled chart patches to declared XYZ references")
    c.add_argument("samples", type=Path, help="JSON produced by chart-sample")
    c.add_argument("reference_csv", type=Path, help="CSV: patch_id,reference_x,reference_y,reference_z")
    c.add_argument("--white-xyz", nargs=3, type=float, required=True, metavar=("X", "Y", "Z"))
    c.add_argument("--illuminant", required=True)
    c.add_argument("--observer", required=True)
    c.add_argument("--provenance", required=True, help="citation, chart batch/measurement source, and conditions")
    c.add_argument("--lut", type=Path, help="optional precomputed correction LUT for held-out comparison")
    c.add_argument("--fit-patch-ids", help="comma-separated IDs used to fit the supplied LUT; excluded from evaluation")
    c.add_argument("--preview-output", type=Path, help="optional side-by-side sRGB PNG preview; requires --lut")
    c.add_argument("--output", type=Path)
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
    elif args.command == "chart-sample":
        with Image.open(args.image) as opened:
            if opened.info.get("icc_profile"):
                raise ValueError("image has an embedded ICC profile; transform it explicitly before chart sampling")
            image = np.asarray(opened)
        if image.ndim != 3 or image.shape[-1] != 3:
            raise ValueError("chart-sample requires a three-channel RGB image without alpha")
        if args.corners:
            corners = np.asarray(json.loads(args.corners.read_text(encoding="utf-8")), dtype=float)
            detector = {"detector": "caller-supplied corner coordinates", "source_values_modified": False}
        else:
            detector = detect_colorchecker24(image, preview_ceiling=args.preview_ceiling or args.code_value_maximum)
            corners = detector["corners"]
        sampled = extract_colorchecker24(image, corners, clip_ceiling=args.clip_ceiling)
        values = sampled["patch_values"].astype(float)
        code_maximum = args.code_value_maximum
        if args.encoding != "unknown":
            if code_maximum is None:
                code_maximum = float(np.iinfo(image.dtype).max) if np.issubdtype(image.dtype, np.integer) else 1.0
            if not np.isfinite(code_maximum) or code_maximum <= 0 or np.any(values > code_maximum):
                raise ValueError("code-value maximum must be positive and at least as large as sampled values")
            values /= code_maximum
        report = {"schema_version": "1.0", "source_image": str(args.image), "input_encoding": args.encoding,
                  "source_dtype": str(image.dtype), "source_shape": list(image.shape),
                  "source_code_value_maximum": code_maximum,
                  "detector": {key: value.tolist() if isinstance(value, np.ndarray) else value for key, value in detector.items()},
                  "sampling": sampled["sampling"], "patch_ids": sampled["patch_ids"],
                  "patch_values": values.tolist(), "patch_quality": sampled["patch_quality"],
                  "diagnostics": None if args.encoding == "unknown" else patch_diagnostics(values, encoding=args.encoding),
                  "source_modified": False}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2, sort_keys=True))
    elif args.command == "chart-compare":
        sampled = json.loads(args.samples.read_text(encoding="utf-8"))
        if sampled.get("input_encoding") not in ("srgb-d65", "linear-srgb-d65"):
            raise ValueError("chart comparison requires samples explicitly declared as sRGB-D65 or linear-sRGB-D65")
        with args.reference_csv.open(newline="", encoding="utf-8") as stream:
            reference_rows = list(csv.DictReader(stream))
        required = ("patch_id", "reference_x", "reference_y", "reference_z")
        if not reference_rows or any(column not in reference_rows[0] for column in required):
            raise ValueError("reference CSV requires columns: " + ",".join(required))
        sample_by_id = dict(zip(sampled["patch_ids"], sampled["patch_values"]))
        reference_ids = [row["patch_id"] for row in reference_rows]
        if len(set(reference_ids)) != len(reference_ids) or any(patch_id not in sample_by_id for patch_id in reference_ids):
            raise ValueError("reference patch IDs must be unique and present in sampled chart data")
        fit_ids = [value.strip() for value in args.fit_patch_ids.split(",") if value.strip()] if args.fit_patch_ids else []
        if args.lut and not fit_ids:
            raise ValueError("--lut requires --fit-patch-ids so fit samples can be excluded from validation")
        if len(set(fit_ids)) != len(fit_ids):
            raise ValueError("fit patch IDs must be unique")
        unknown_fit_ids = set(fit_ids) - set(sample_by_id)
        if unknown_fit_ids:
            raise ValueError("fit patch IDs must be present in the sampled chart: " + ",".join(sorted(unknown_fit_ids)))
        evaluation_rows = [row for row in reference_rows if row["patch_id"] not in fit_ids]
        if args.lut and not evaluation_rows:
            raise ValueError("the held-out evaluation set is empty after excluding fit patch IDs")
        references = np.asarray([[float(row["reference_x"]), float(row["reference_y"]), float(row["reference_z"])]
                                 for row in evaluation_rows], dtype=float)
        if not np.allclose(np.asarray(args.white_xyz, dtype=float), [0.95047, 1.0, 1.08883], atol=5e-4):
            raise ValueError("RGB comparison currently supports CIE D65 XYZ only; transform measured RGB to XYZ under the reference conditions first")
        measured = np.asarray([sample_by_id[row["patch_id"]] for row in evaluation_rows], dtype=float)
        report = {"schema_version": "1.0", "reference_conditions": {"illuminant": args.illuminant,
                  "observer": args.observer, "white_xyz": args.white_xyz, "provenance": args.provenance},
                  "fit_patch_ids_excluded_from_evaluation": fit_ids,
                  "evaluation_patch_ids": [row["patch_id"] for row in evaluation_rows],
                  "before": compare_rgb_patches(measured, references, encoding=sampled["input_encoding"],
                      reference_white_xyz=np.asarray(args.white_xyz), illuminant=args.illuminant,
                      observer=args.observer, patch_ids=[row["patch_id"] for row in evaluation_rows],
                      provenance=args.provenance)}
        if args.lut:
            if sampled["input_encoding"] != "srgb-d65":
                raise ValueError("the current .cube interface accepts sRGB-D65 code values only")
            corrected = apply_lut(measured, read_cube(args.lut))
            report["correction_lut"] = str(args.lut)
            report["after"] = compare_rgb_patches(corrected, references, encoding="srgb-d65",
                reference_white_xyz=np.asarray(args.white_xyz), illuminant=args.illuminant,
                observer=args.observer, patch_ids=[row["patch_id"] for row in evaluation_rows],
                provenance=args.provenance)
            report["after"]["comparison_space_note"] = "the existing .cube interface is sRGB-D65; use only with matching references"
            report["change"] = {"mean_delta_e_2000": report["after"]["mean_delta_e_2000"] - report["before"]["mean_delta_e_2000"],
                                "median_delta_e_2000": report["after"]["median_delta_e_2000"] - report["before"]["median_delta_e_2000"],
                                "p95_delta_e_2000": report["after"]["p95_delta_e_2000"] - report["before"]["p95_delta_e_2000"],
                                "mean_delta_e_reduced": report["after"]["mean_delta_e_2000"] < report["before"]["mean_delta_e_2000"]}
            if args.preview_output:
                source_path = Path(sampled["source_image"])
                with Image.open(source_path) as opened:
                    if opened.info.get("icc_profile"):
                        raise ValueError("visual preview refuses embedded ICC profiles; transform the image explicitly first")
                    source_image = np.asarray(opened)
                if source_image.ndim != 3 or source_image.shape[-1] != 3:
                    raise ValueError("visual preview requires a three-channel RGB source image")
                maximum = float(sampled.get("source_code_value_maximum") or np.iinfo(source_image.dtype).max)
                if maximum <= 0 or np.any(source_image > maximum):
                    raise ValueError("sample source code-value maximum is invalid for visual preview")
                before_preview = np.clip(source_image.astype(float) / maximum, 0, 1)
                after_preview = apply_lut(before_preview, read_cube(args.lut))
                comparison = np.concatenate((before_preview, after_preview), axis=1)
                rendered_preview = np.rint(np.clip(comparison, 0, 1) * 255).astype(np.uint8)
                args.preview_output.parent.mkdir(parents=True, exist_ok=True)
                Image.fromarray(rendered_preview).save(args.preview_output)
                report["visual_comparison"] = {"path": str(args.preview_output), "layout": "before left; LUT output right",
                    "source_modified": False, "interpretation": "sRGB preview for inspection; numerical held-out report remains authoritative"}
        elif args.preview_output:
            raise ValueError("--preview-output requires --lut")
        rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(rendered, encoding="utf-8")
        print(rendered)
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
