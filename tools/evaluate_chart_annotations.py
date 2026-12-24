"""Compare detector runs with independently reviewed ColorChecker annotations."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

try:
    from tools.benchmark_colorchecker_detection import corner_error_pixels
except ModuleNotFoundError:  # direct `python tools/evaluate_chart_annotations.py` invocation
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from tools.benchmark_colorchecker_detection import corner_error_pixels


def _annotation_resolved(label: dict | None) -> bool:
    if not label or not label.get("reviewer"):
        return False
    status = label.get("status")
    if status == "verified_absent":
        return bool(label.get("review_note"))
    if status != "verified_present":
        return False
    corners = np.asarray(label.get("corners_xy", []), dtype=float)
    ids = label.get("verified_patch_ids", [])
    uncertainty = label.get("annotation_uncertainty_px")
    return (corners.shape == (4, 2) and np.isfinite(corners).all() and len(set(ids)) == 24
            and uncertainty is not None and float(uncertainty) >= 0
            and label.get("orientation", {}).get("rotation_clockwise_degrees") in {0, 90, 180, 270})


def _metrics(report: dict, labels: dict, split_paths: set[str], *, dataset_paths: set[str]) -> dict:
    included = sorted(dataset_paths & split_paths)
    resolved = [path for path in included if _annotation_resolved(labels.get(path))]
    tp = fp = fn = tn = 0
    errors_px, errors_norm, ordered = [], [], []
    complete_success = complete_total = 0
    report_by_path = {record["path"]: record for record in report["images"]}
    for path in resolved:
        label = labels[path]
        pred = bool(report_by_path.get(path, {}).get("detection_success", False))
        present = label["status"] == "verified_present"
        if present and pred: tp += 1
        elif not present and pred: fp += 1
        elif present: fn += 1
        else: tn += 1
        if present:
            complete_total += 1
            complete_success += int(bool(report_by_path.get(path, {}).get("sampling_success", False)))
            corners = label.get("corners_xy")
            auto = report_by_path.get(path, {}).get("corners_xy")
            if corners is not None and auto is not None:
                comparison = corner_error_pixels(np.asarray(auto), np.asarray(corners))
                size = report_by_path[path]["dimensions"]
                diagonal = float(np.hypot(*size))
                errors_px.append(comparison["mean_corner_error_px"])
                errors_norm.append(comparison["mean_corner_error_px"] / diagonal)
                ordered.append(bool(comparison["assignment_manual_indices"] == [0, 1, 2, 3]))
    denominator = tp + fp
    recall_denominator = tp + fn
    def summary(values: list[float]) -> dict:
        if not values:
            return {"count": 0, "mean": None, "median": None, "p95": None}
        return {"count": len(values), "mean": float(np.mean(values)), "median": float(np.median(values)),
                "p95": float(np.percentile(values, 95))}
    return {"included_images": len(included), "resolved_images": len(resolved),
            "unresolved_images": len(included) - len(resolved), "true_positive": tp, "false_positive": fp,
            "false_negative": fn, "true_negative": tn,
            "precision": tp / denominator if denominator else None,
            "recall": tp / recall_denominator if recall_denominator else None,
            "corner_error_px": summary(errors_px), "corner_error_normalized_by_image_diagonal": summary(errors_norm),
            "patch_order_accuracy": sum(ordered) / len(ordered) if ordered else None,
            "patch_order_reviewed_count": len(ordered),
            "complete_24_patch_extraction_success_count": complete_success,
            "verified_present_count": complete_total,
            "complete_24_patch_extraction_success_rate": complete_success / complete_total if complete_total else None}


def evaluate(report_path: Path, annotation_path: Path, split_path: Path, *, candidate_path: Path | None = None) -> dict:
    baseline = json.loads(report_path.read_text(encoding="utf-8"))
    annotation_doc = json.loads(annotation_path.read_text(encoding="utf-8"))
    split = json.loads(split_path.read_text(encoding="utf-8"))
    labels = {item["path"]: item for item in annotation_doc["images"]}
    data_paths = {record["path"] for record in baseline["images"]}
    resolved_all = {path for path in data_paths if _annotation_resolved(labels.get(path))}
    all_resolved = resolved_all == data_paths
    groups = {"all_resolved": data_paths,
              "development": {x["path"] for x in split["development"]},
              "held_out": {x["path"] for x in split["holdout"]}}
    result = {"schema_version": "1.0", "dataset": baseline.get("dataset"),
              "annotations_complete": all_resolved, "resolved_annotation_count": len(resolved_all),
              "total_image_count": len(data_paths),
              "warning": None if all_resolved else "Ground truth is incomplete; all-image precision/recall and accuracy claims are withheld.",
              "baseline": {name: _metrics(baseline, labels, paths, dataset_paths=data_paths) for name, paths in groups.items()}}
    if candidate_path:
        candidate = json.loads(candidate_path.read_text(encoding="utf-8"))
        result["candidate"] = {name: _metrics(candidate, labels, paths, dataset_paths=data_paths) for name, paths in groups.items()}
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline_report", type=Path)
    parser.add_argument("annotations", type=Path)
    parser.add_argument("split", type=Path)
    parser.add_argument("--candidate", type=Path, help="optional improved run for paired comparison")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = evaluate(args.baseline_report, args.annotations, args.split, candidate_path=args.candidate)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"annotations_complete": result["annotations_complete"],
                      "resolved_annotation_count": result["resolved_annotation_count"],
                      "total_image_count": result["total_image_count"],
                      "warning": result["warning"]}, indent=2))


if __name__ == "__main__":
    main()
