import csv
import json
import sys

import numpy as np
import pytest

from chroma_ai.cli import main
from chroma_ai.lut import GradeSettings, grade_rgb


def test_auto_grade_cli_builds_lut_and_validates_matched_reference(tmp_path, monkeypatch, capsys):
    scene = np.full((8, 8, 3), 0.09, dtype=np.float32)
    mask = np.ones((8, 8), dtype=bool)
    scene_path, neutral_path, anchor_path = (tmp_path / "scene.npy", tmp_path / "neutral.npy", tmp_path / "anchor.npy")
    np.save(scene_path, scene)
    np.save(neutral_path, mask)
    np.save(anchor_path, mask)

    source = np.array([[0.0, 0.0, 0.0], [0.25, 0.25, 0.25], [0.5, 0.5, 0.5], [0.75, 0.75, 0.75]])
    reference, _ = grade_rgb(source, GradeSettings(exposure_stops=1.0))
    validation_path = tmp_path / "matched.csv"
    with validation_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["id", "input_r", "input_g", "input_b", "reference_r", "reference_g", "reference_b"])
        for index, (before, after) in enumerate(zip(source, reference)):
            writer.writerow([f"patch-{index}", *before, *after])

    lut_path, report_path = tmp_path / "grade.cube", tmp_path / "report.json"
    monkeypatch.setattr(sys, "argv", ["chroma", "auto-grade", str(scene_path),
        "--working-space", "linear-srgb-d65", "--neutral-mask", str(neutral_path),
        "--exposure-anchor-mask", str(anchor_path), "--validation-csv", str(validation_path),
        "--lut", str(lut_path), "--report", str(report_path), "--size", "17"])
    main()

    emitted = json.loads(capsys.readouterr().out)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert lut_path.exists()
    assert "LUT_3D_SIZE 17" in lut_path.read_text(encoding="ascii")
    assert emitted["decisions"]["exposure"]["stops"] == pytest.approx(1.0)
    assert report["validation"]["summary"]["patch_count"] == len(source)
    # The .cube writer stores nine decimal places; validate to that serialization precision.
    assert report["validation"]["summary"]["mean_delta_e_2000"] < 2e-6
    assert report["source_modified"] is False
