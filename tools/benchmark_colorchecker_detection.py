"""Benchmark Classic 24 detection and sampling on a locally acquired dataset.

The report covers chart geometry and patch extraction only. It does not infer
camera color accuracy from rendered JPEG values.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import itertools
import json
from pathlib import Path
import time

import numpy as np
from PIL import Image, ImageDraw

from chroma_ai.chart import PATCH_IDS, detect_colorchecker24, extract_colorchecker24


IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def corner_error_pixels(automatic: np.ndarray, manual: np.ndarray) -> dict:
    """Return minimum one-to-one corner error, independent of start corner/order."""
    auto, truth = np.asarray(automatic, dtype=float), np.asarray(manual, dtype=float)
    if auto.shape != (4, 2) or truth.shape != (4, 2) or not np.isfinite(auto).all() or not np.isfinite(truth).all():
        raise ValueError("automatic and manual corners must each be four finite (x, y) points")
    distances = np.linalg.norm(auto[:, None, :] - truth[None, :, :], axis=2)
    assignment = min(itertools.permutations(range(4)), key=lambda order: sum(distances[i, order[i]] for i in range(4)))
    errors = [float(distances[i, assignment[i]]) for i in range(4)]
    return {"corner_errors_px": errors, "mean_corner_error_px": float(np.mean(errors)),
            "max_corner_error_px": max(errors), "assignment_manual_indices": list(assignment)}


def _draw_overlay(image: Image.Image, corners: np.ndarray, path: Path, filename: str) -> None:
    view = image.convert("RGB").copy()
    draw = ImageDraw.Draw(view)
    points = [tuple(map(float, p)) for p in corners]
    draw.line(points + points[:1], fill=(0, 255, 80), width=max(2, min(view.size) // 600))
    # Interpolate the nominal 6 x 4 patch lattice through the four chart corners.
    tl, tr, br, bl = np.asarray(corners, dtype=float)
    for row in range(5):
        v = row / 4
        left, right = tl * (1 - v) + bl * v, tr * (1 - v) + br * v
        a, b = tuple(left), tuple(right)
        draw.line([a, b], fill=(0, 255, 255), width=max(1, min(view.size) // 1200))
    for column in range(7):
        u = column / 6
        top, bottom = tl * (1 - u) + tr * u, bl * (1 - u) + br * u
        draw.line([tuple(top), tuple(bottom)], fill=(0, 255, 255), width=max(1, min(view.size) // 1200))
    for index, patch_id in enumerate(PATCH_IDS):
        row, column = divmod(index, 6)
        u, v = (column + 0.5) / 6, (row + 0.5) / 4
        p = tl * (1-u)*(1-v) + tr*u*(1-v) + br*u*v + bl*(1-u)*v
        label = str(index + 1)
        x, y = float(p[0]), float(p[1])
        draw.rectangle((x - 8, y - 7, x + 8, y + 8), fill=(0, 0, 0))
        draw.text((x - 4, y - 6), label, fill=(255, 255, 255))
    path.parent.mkdir(parents=True, exist_ok=True)
    view.save(path, quality=92)


def benchmark(image_dir: Path, output: Path, overlays: Path, *, expected_count: int | None = None,
              manual_corners: dict | None = None, manual_review_metadata: dict | None = None) -> dict:
    files = sorted(path for path in image_dir.rglob("*") if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES)
    if expected_count is not None and len(files) != expected_count:
        raise ValueError(f"expected {expected_count} images, found {len(files)}")
    if not files:
        raise ValueError("no supported images found")
    records = []
    for path in files:
        relative = path.relative_to(image_dir).as_posix()
        item = {"path": relative, "sha256": sha256(path), "detection_success": False, "sampling_success": False}
        try:
            with Image.open(path) as opened:
                image = opened.convert("RGB")
                pixels = np.asarray(image)
            item["dimensions"] = [image.width, image.height]
            start = time.perf_counter()
            detected = detect_colorchecker24(pixels, preview_ceiling=255)
            item["detection_seconds"] = time.perf_counter() - start
            corners = detected["corners"]
            item["detection_success"] = True
            item["detector"] = detected["detector"]
            item["opencv_version"] = detected["opencv_version"]
            item["corners_xy"] = corners.tolist()
            _draw_overlay(image, corners, overlays / f"{path.stem}_detected.jpg", relative)
            try:
                sampled = extract_colorchecker24(pixels, corners, clip_ceiling=255, allow_partial=True)
                item["patch_count"] = sum("failure" not in patch for patch in sampled["patch_quality"])
                item["patch_ids"] = sampled["patch_ids"]
                item["failed_patch_ids"] = sampled["failed_patch_ids"]
                if sampled["failed_patch_ids"]:
                    item["sampling_failure"] = {patch["patch_id"]: patch["failure"] for patch in sampled["patch_quality"] if patch.get("failure")}
                item["patch_quality"] = sampled["patch_quality"]
                item["total_clipped_samples"] = int(sum(p["clipped_samples"] for p in sampled["patch_quality"]))
                item["total_outlier_samples"] = int(sum(p["outlier_samples"] for p in sampled["patch_quality"]))
                item["total_retained_samples"] = int(sum(p["retained_samples"] for p in sampled["patch_quality"]))
                item["sampling_success"] = item["patch_count"] == 24
            except Exception as error:
                item["sampling_failure"] = f"{type(error).__name__}: {error}"
        except Exception as error:
            item["detection_failure"] = f"{type(error).__name__}: {error}"
        if manual_corners and relative in manual_corners and "corners_xy" in item:
            annotation = manual_corners[relative]
            annotation = annotation if isinstance(annotation, dict) else {"corners_xy": annotation}
            comparison = corner_error_pixels(np.asarray(item["corners_xy"]), np.asarray(annotation["corners_xy"]))
            diagonal = float(np.hypot(*item["dimensions"]))
            comparison["mean_corner_error_fraction_of_diagonal"] = comparison["mean_corner_error_px"] / diagonal
            comparison["annotation_uncertainty_px"] = annotation.get("uncertainty_px")
            comparison["patch_order_reviewed"] = bool(annotation.get("patch_order_reviewed", False))
            comparison["review_note"] = annotation.get("review_note")
            item["manual_geometry_comparison"] = comparison
        records.append(item)
    detected_records = [record for record in records if record["detection_success"]]
    successful = [record for record in records if record.get("sampling_success")]
    manual_records = [record["manual_geometry_comparison"] for record in records if "manual_geometry_comparison" in record]
    patch_quality = [patch for record in records for patch in record.get("patch_quality", [])]
    patch_attempted_images = sum(bool(record.get("patch_quality")) for record in records)
    patch_failures = Counter(patch["patch_id"] for patch in patch_quality if patch.get("failure"))
    patch_counts = {patch_id: {"failed_image_count": patch_failures[patch_id],
                               "attempted_image_count": patch_attempted_images,
                               "success_rate": (patch_attempted_images - patch_failures[patch_id]) / patch_attempted_images if patch_attempted_images else None}
                    for patch_id in PATCH_IDS}
    sample_totals = {"sample_locations_evaluated": int(sum(p["candidate_samples"] + p["clipped_samples"] for p in patch_quality)),
                     "retained": int(sum(p["retained_samples"] for p in patch_quality)),
                     "clipped": int(sum(p["clipped_samples"] for p in patch_quality)),
                     "mad_outliers": int(sum(p["outlier_samples"] for p in patch_quality)),
                     "available_but_not_retained_due_to_insufficient_samples": int(sum(max(0, p["candidate_samples"] - p["outlier_samples"] - p["retained_samples"]) for p in patch_quality))}
    report = {
        "schema_version": "1.0", "benchmark": "real-world ColorChecker detection and patch sampling",
        "dataset": "Colourlab Image Database: Imai's ColorCheckers (CID:ICC)",
        "dataset_doi": "https://doi.org/10.18710/K7ZFM5", "license": "CC0 1.0",
        "scope": "chart detection, geometry, patch extraction; no colorimetric accuracy claim",
        "image_count": len(files), "detection_success_count": len(detected_records),
        "detection_failure_count": len(files) - len(detected_records),
        "detection_success_rate": len(detected_records) / len(files),
        "all_24_patch_extraction_count": len(successful), "all_24_patch_extraction_rate": len(successful) / len(files),
        "sampling_failure_count": len(detected_records) - len(successful),
        "patch_extraction_attempt_count": len(patch_quality),
        "patch_extraction_failure_count": sum(patch_failures.values()),
        "per_patch_extraction": patch_counts,
        "sample_totals_across_valid_chart_geometries": sample_totals,
        "manual_reviewed_count": len(manual_records),
        "manual_review_metadata": manual_review_metadata or {},
        "manual_geometry": {"mean_corner_error_px": float(np.mean([m["mean_corner_error_px"] for m in manual_records])) if manual_records else None,
                            "p95_corner_error_px": float(np.percentile([m["mean_corner_error_px"] for m in manual_records], 95)) if manual_records else None,
                            "warning": "manual corner coordinates require independent human annotation; absent annotations are not inferred"},
        "images": records,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image_dir", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--overlays", type=Path, required=True)
    parser.add_argument("--expected-count", type=int, default=43)
    parser.add_argument("--manual-corners", type=Path, help="JSON mapping relative image paths to four manually reviewed corners")
    args = parser.parse_args()
    document = json.loads(args.manual_corners.read_text(encoding="utf-8")) if args.manual_corners else None
    manual = document.get("annotations", document) if document else None
    metadata = document.get("metadata", {}) if document else None
    report = benchmark(args.image_dir, args.output, args.overlays, expected_count=args.expected_count,
                       manual_corners=manual, manual_review_metadata=metadata)
    print(json.dumps({key: report[key] for key in ("image_count", "detection_success_count", "detection_success_rate",
                                                   "all_24_patch_extraction_count", "all_24_patch_extraction_rate", "manual_reviewed_count")}, indent=2))


if __name__ == "__main__":
    main()
