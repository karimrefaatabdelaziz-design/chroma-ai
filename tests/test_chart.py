import csv
import json
import sys

import numpy as np
import pytest
from PIL import Image

from chroma_ai.chart import PATCH_IDS, compare_patch_xyz, compare_rgb_patches, detect_colorchecker24, extract_colorchecker24, patch_diagnostics
from chroma_ai.cli import main
from chroma_ai.color import linear_to_xyz, srgb_to_linear
from chroma_ai.lut import GradeSettings, write_cube
from tools.acquire_imai_cid_icc import inspect_metadata, safe_extract
from tools.build_colorchecker_review import build as build_review
from tools.benchmark_colorchecker_detection import corner_error_pixels
from tools.create_benchmark_split import split_images
from tools.evaluate_chart_annotations import evaluate
from tools.prepare_real_dataset import inspect_dataset


def make_chart():
    tile = 24
    chart = np.zeros((4 * tile, 6 * tile, 3), dtype=np.uint8)
    rgb = []
    for index in range(24):
        if index >= 18:
            neutral = index - 18
            value = np.array([225 - neutral * 24, 220 - neutral * 23, 215 - neutral * 22], dtype=np.uint8)
        else:
            value = np.array([30 + index * 7, 40 + index * 5, 50 + index * 4], dtype=np.uint8)
        row, column = divmod(index, 6)
        chart[row * tile:(row + 1) * tile, column * tile:(column + 1) * tile] = value
        rgb.append(value / 255.0)
    return chart, np.asarray(rgb)


def make_detector_chart():
    swatches = np.array([
        [115, 82, 68], [194, 150, 130], [98, 122, 157], [87, 108, 67], [133, 128, 177], [103, 189, 170],
        [214, 126, 44], [80, 91, 166], [193, 90, 99], [94, 60, 108], [157, 188, 64], [224, 163, 46],
        [56, 61, 150], [70, 148, 73], [175, 54, 60], [231, 199, 31], [187, 86, 149], [8, 133, 161],
        [243, 243, 242], [200, 200, 200], [160, 160, 160], [122, 122, 121], [85, 85, 85], [52, 52, 52],
    ], dtype=np.uint8).reshape(4, 6, 3)
    image = np.full((220, 340, 3), 30, dtype=np.uint8)
    for row in range(4):
        for column in range(6):
            y, x = 40 + row * 32, 40 + column * 42
            image[y:y + 28, x:x + 38] = swatches[row, column]
    return image


def test_opencv_mcc_detects_classic_24_and_returns_canonical_corners():
    image = np.rot90(make_detector_chart()).copy()
    result = detect_colorchecker24(image)
    corners = result["corners"]
    assert result["detector"].startswith("OpenCV contrib mcc")
    assert corners.shape == (4, 2)
    sampled = extract_colorchecker24(image, corners)
    assert sampled["patch_values"][0] == pytest.approx([115, 82, 68], abs=2)
    assert sampled["patch_values"][-1] == pytest.approx([52, 52, 52], abs=2)


def test_mad_filter_removes_nonclipped_reflection_outlier():
    chart, _ = make_chart()
    chart[10, 10] = [250, 250, 250]
    corners = np.array([[0, 0], [chart.shape[1] - 1, 0],
                        [chart.shape[1] - 1, chart.shape[0] - 1], [0, chart.shape[0] - 1]])
    result = extract_colorchecker24(chart, corners, samples_per_axis=12)
    assert result["patch_quality"][0]["outlier_samples"] == 1


def test_chart_extraction_samples_central_patch_interiors_and_rejects_outliers():
    chart, expected = make_chart()
    chart[10, 10] = [255, 255, 255]  # isolated clipped specular-like outlier inside first patch
    corners = np.array([[0, 0], [chart.shape[1] - 1, 0],
                        [chart.shape[1] - 1, chart.shape[0] - 1], [0, chart.shape[0] - 1]])
    result = extract_colorchecker24(chart, corners, samples_per_axis=12, clip_ceiling=255)
    assert result["patch_ids"] == list(PATCH_IDS)
    assert np.allclose(result["patch_values"][1:] / 255.0, expected[1:], atol=0.0)
    assert result["patch_quality"][0]["clipped_samples"] == 1
    assert result["patch_quality"][0]["retained_samples"] == 143
    assert result["sampling"]["input_scale_preserved"] is True


def test_chart_extraction_rejects_invalid_corners_and_insufficient_valid_samples():
    image = np.ones((40, 60, 3), dtype=float) * 0.4
    with pytest.raises(ValueError, match="four finite"):
        extract_colorchecker24(image, np.zeros((3, 2)))
    with pytest.raises(ValueError, match="convex quadrilateral"):
        extract_colorchecker24(image, np.array([[0, 0], [30, 30], [0, 30], [30, 0]]))
    image[:20, :20] = 1.0
    corners = np.array([[0, 0], [59, 0], [59, 39], [0, 39]])
    with pytest.raises(ValueError, match="too few usable"):
        extract_colorchecker24(image, corners, clip_ceiling=1.0, minimum_samples=12)


def test_partial_chart_extraction_reports_each_failed_patch_and_keeps_other_patch_metrics():
    image = np.full((40, 60, 3), 120, dtype=np.uint8)
    image[:10, :10] = 255
    corners = np.array([[0, 0], [59, 0], [59, 39], [0, 39]])
    report = extract_colorchecker24(image, corners, clip_ceiling=255, allow_partial=True)
    assert report["failed_patch_ids"] == ["dark_skin"]
    assert report["patch_quality"][0]["failure"] == "too_few_usable_interior_samples"
    assert report["patch_quality"][0]["clipped_samples"] > 0
    assert len([patch for patch in report["patch_quality"] if "failure" not in patch]) == 23
    assert np.isnan(report["patch_values"][0]).all()


def test_chart_patch_diagnostics_are_explicitly_proxy_measurements():
    _, values = make_chart()
    report = patch_diagnostics(values, encoding="srgb-d65")
    assert report["white_balance_proxy"]["method"].startswith("neutral-patch")
    assert report["tonal_response"]["interpretation"].startswith("measured output")
    assert report["tonal_response"]["neutral_patch_relative_y"][-1] < report["tonal_response"]["neutral_patch_relative_y"][0]


def test_xyz_comparison_reports_declared_conditions_and_zero_for_identical_values():
    xyz = np.array([[0.2, 0.3, 0.1], [0.8, 0.7, 0.4]])
    report = compare_patch_xyz(xyz, xyz, reference_white_xyz=np.array([0.95047, 1.0, 1.08883]),
                               illuminant="CIE D65", observer="CIE 1931 2 degree",
                               patch_ids=["a", "b"], provenance="measured reference batch 123")
    assert report["same_colorimetric_conditions_declared"] is True
    assert report["mean_delta_e_2000"] == pytest.approx(0.0, abs=1e-12)
    assert report["p95_delta_e_2000"] == pytest.approx(0.0, abs=1e-12)
    assert report["chromaticity"]["mean_delta_xy"] == pytest.approx(0.0, abs=1e-12)
    with pytest.raises(ValueError, match="provenance"):
        compare_patch_xyz(xyz, xyz, reference_white_xyz=np.array([1.0, 1.0, 1.0]),
                          illuminant="D65", observer="2 degree", provenance="")
    with pytest.raises(ValueError, match="D65 / CIE 1931 2 degree"):
        compare_rgb_patches(np.array([[0.5, 0.5, 0.5]]), np.array([[0.2, 0.2, 0.2]]),
                            encoding="srgb-d65", illuminant="CIE A", observer="CIE 1931 2 degree",
                            provenance="test")
    black = compare_patch_xyz(np.zeros((1, 3)), np.zeros((1, 3)), reference_white_xyz=np.array([1, 1, 1]),
                              illuminant="D65", observer="2 degree", patch_ids=["black"], provenance="reference")
    json.dumps(black, allow_nan=False)
    assert black["chromaticity"]["patches"][0]["measured_xy"] is None


def test_chart_cli_samples_and_compares_with_lut_only_on_declared_held_out_patches(tmp_path, monkeypatch, capsys):
    chart, rgb = make_chart()
    image_path, corners_path = tmp_path / "chart.png", tmp_path / "corners.json"
    Image.fromarray(chart).save(image_path)
    corners_path.write_text(json.dumps([[0, 0], [chart.shape[1] - 1, 0],
                                        [chart.shape[1] - 1, chart.shape[0] - 1], [0, chart.shape[0] - 1]]))
    samples_path, reference_path = tmp_path / "samples.json", tmp_path / "references.csv"
    monkeypatch.setattr(sys, "argv", ["chroma", "chart-sample", str(image_path), "--corners", str(corners_path),
        "--encoding", "srgb-d65", "--code-value-maximum", "255", "--clip-ceiling", "255", "--output", str(samples_path)])
    main()
    capsys.readouterr()

    xyz = linear_to_xyz(srgb_to_linear(rgb))
    with reference_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["patch_id", "reference_x", "reference_y", "reference_z"])
        for patch_id, color in zip(PATCH_IDS, xyz):
            writer.writerow([patch_id, *color])
    lut_path = tmp_path / "identity.cube"
    write_cube(lut_path, GradeSettings(), size=3)
    preview_path = tmp_path / "before-after.png"
    original = np.asarray(Image.open(image_path)).copy()
    monkeypatch.setattr(sys, "argv", ["chroma", "chart-compare", str(samples_path), str(reference_path),
        "--white-xyz", "0.95047", "1.0", "1.08883", "--illuminant", "CIE D65",
        "--observer", "CIE 1931 2 degree", "--provenance", "declared D65 reference test table",
        "--lut", str(lut_path), "--fit-patch-ids", "dark_skin", "--preview-output", str(preview_path)])
    main()
    report = json.loads(capsys.readouterr().out)
    assert report["fit_patch_ids_excluded_from_evaluation"] == ["dark_skin"]
    assert len(report["evaluation_patch_ids"]) == 23
    assert report["before"]["mean_delta_e_2000"] == pytest.approx(0.0, abs=0.0001)
    assert report["after"]["mean_delta_e_2000"] == pytest.approx(0.0, abs=0.0001)
    assert report["change"]["mean_delta_e_reduced"] is False
    assert Image.open(preview_path).size == (chart.shape[1] * 2, chart.shape[0])
    assert np.array_equal(np.asarray(Image.open(image_path)), original)


def test_chart_after_comparison_requires_disjoint_fit_declaration(tmp_path, monkeypatch):
    samples = {"input_encoding": "srgb-d65", "patch_ids": ["a"], "patch_values": [[0.2, 0.2, 0.2]]}
    samples_path, reference_path = tmp_path / "samples.json", tmp_path / "reference.csv"
    samples_path.write_text(json.dumps(samples))
    reference_path.write_text("patch_id,reference_x,reference_y,reference_z\na,0.03,0.03,0.03\n")
    monkeypatch.setattr(sys, "argv", ["chroma", "chart-compare", str(samples_path), str(reference_path),
        "--white-xyz", "0.95047", "1", "1.08883", "--illuminant", "D65", "--observer", "2 degree",
        "--provenance", "reference", "--lut", str(tmp_path / "missing.cube")])
    with pytest.raises(ValueError, match="fit-patch-ids"):
        main()


def test_dataset_lock_records_hashes_without_copying_or_claiming_rights(tmp_path):
    source = tmp_path / "local-data"
    source.mkdir()
    image_path = source / "sample.png"
    Image.fromarray(np.zeros((8, 10, 3), dtype=np.uint8)).save(image_path)
    manifest = inspect_dataset("gehler-shi-2010", source, image_count=1)
    assert manifest["image_or_raw_file_count"] == 1
    assert len(manifest["files"][0]["sha256"]) == 64
    assert manifest["reuse_authorized_by_this_manifest"] is False
    assert manifest["files"][0]["image"] == {"width": 10, "height": 8, "mode": "RGB", "icc_profile_present": False}
    with pytest.raises(ValueError, match="expected 568"):
        inspect_dataset("gehler-shi-2010", source, image_count=568)


def test_real_benchmark_corner_error_is_order_invariant_and_reports_pixel_error():
    manual = np.array([[10, 20], [110, 20], [110, 80], [10, 80]], dtype=float)
    automatic = manual[[2, 3, 0, 1]] + np.array([3, 4])
    report = corner_error_pixels(automatic, manual)
    assert report["mean_corner_error_px"] == pytest.approx(5.0)
    assert report["max_corner_error_px"] == pytest.approx(5.0)
    with pytest.raises(ValueError, match="four finite"):
        corner_error_pixels(automatic[:3], manual)


def test_imai_acquisition_requires_live_cc0_metadata_and_rejects_archive_path_escape(tmp_path):
    metadata = {"data": {"latestVersion": {"license": {"rightsIdentifier": "CC0-1.0"}, "files": [
        {"restricted": False, "dataFile": {"filename": "ImaiCCDataset.zip", "id": 245631,
                                              "filesize": 257406537, "md5": "d68a6fa909c61608c1e50aa2eb233a59"}}
    ]}}}
    license_info, archive = inspect_metadata(metadata)
    assert license_info["rightsIdentifier"] == "CC0-1.0"
    assert archive["id"] == 245631
    metadata["data"]["latestVersion"]["license"]["rightsIdentifier"] = ""
    with pytest.raises(ValueError, match="not CC0-1.0"):
        inspect_metadata(metadata)

    import zipfile
    archive_path = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(archive_path, "w") as bundle:
        bundle.writestr("../outside.txt", "no")
    with pytest.raises(ValueError, match="unsafe archive member path"):
        safe_extract(archive_path, tmp_path / "extracted")


def test_manual_review_builder_lists_every_image_and_keeps_detector_overlay_separate(tmp_path):
    images, overlays, output = tmp_path / "images", tmp_path / "overlays", tmp_path / "review"
    images.mkdir(); overlays.mkdir()
    for name in ("one.jpg", "two.jpg"):
        Image.fromarray(np.zeros((20, 30, 3), dtype=np.uint8)).save(images / name)
    Image.fromarray(np.zeros((20, 30, 3), dtype=np.uint8)).save(overlays / "one_detected.jpg")
    report = build_review(images, overlays, output, expected_count=2)
    template = json.loads((output / "manual-annotations-template.json").read_text(encoding="utf-8"))
    sheet = (output / "contact-sheet.html").read_text(encoding="utf-8")
    assert report["image_count"] == report["pending_count"] == 2
    assert report["detector_overlay_count"] == 1
    assert all(x["status"] == "pending" and x["corners_xy"] is None for x in template["images"])
    assert "annotation source" in sheet and "comparison only" in sheet


def test_benchmark_split_is_deterministic_disjoint_and_label_independent():
    lock = {"files": [{"path": f"{i:02}.jpg", "kind": "image-or-raw", "sha256": f"{i:064x}"} for i in range(43)]}
    first = split_images(lock)
    second = split_images(lock)
    development = {x["path"] for x in first["development"]}
    holdout = {x["path"] for x in first["holdout"]}
    assert first == second
    assert (len(development), len(holdout)) == (30, 13)
    assert not development & holdout
    assert "label-independent" in first["method"]


def test_evaluator_withholds_accuracy_until_annotation_is_resolved(tmp_path):
    baseline, labels, split = tmp_path / "baseline.json", tmp_path / "labels.json", tmp_path / "split.json"
    baseline.write_text(json.dumps({"dataset": "fixture", "images": [{"path": "one.jpg", "detection_success": True,
        "sampling_success": True, "corners_xy": [[0,0],[6,0],[6,4],[0,4]], "dimensions": [10,10]}]}))
    labels.write_text(json.dumps({"images": [{"path": "one.jpg", "status": "pending"}]}))
    split.write_text(json.dumps({"development": [{"path": "one.jpg"}], "holdout": []}))
    report = evaluate(baseline, labels, split)
    assert report["annotations_complete"] is False
    assert report["baseline"]["all_resolved"]["precision"] is None
    assert report["warning"] is not None

    labels.write_text(json.dumps({"images": [{"path": "one.jpg", "status": "verified_present", "reviewer": "reviewer-1",
        "orientation": {"rotation_clockwise_degrees": 0}, "annotation_uncertainty_px": 1,
        "corners_xy": [[0,0],[6,0],[6,4],[0,4]], "verified_patch_ids": ["p" + str(i) for i in range(24)]}]}))
    report = evaluate(baseline, labels, split)
    assert report["annotations_complete"] is True
    assert report["baseline"]["all_resolved"]["precision"] == 1.0
    assert report["baseline"]["development"]["patch_order_accuracy"] == 1.0
