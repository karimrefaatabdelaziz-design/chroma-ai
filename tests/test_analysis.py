import numpy as np
import pytest
from chroma_ai.analysis import analyze
from chroma_ai.recommendations import recommend
from chroma_ai.lut import GradeSettings, apply_lut, generate_lut, grade_rgb, read_cube, write_cube
from chroma_ai.validation import delta_e_2000, validate_patches
from chroma_ai.scene import analyze_scene_linear
from chroma_ai.intelligence import decide_grade, fit_reference_grade, write_decision_lut
from chroma_ai.color import linear_to_srgb, linear_to_xyz


def test_neutral_image_has_balanced_gray_world_gains():
    report = analyze(np.full((8, 8, 3), 0.5))
    gains = report["measurements"]["white_balance_estimate"]["diagonal_gains"]
    assert gains == {"red": 1.0, "green": 1.0, "blue": 1.0}
    assert report["input"]["color_space"] == "sRGB"


def test_clipping_and_shadow_fractions_are_measured():
    image = np.array([[[1, 1, 1], [0, 0, 0]]], dtype=float)
    report = analyze(image)
    assert report["measurements"]["highlights"]["fraction_above_0_99"] == 0.5
    assert report["measurements"]["shadows"]["fraction_below_0_01"] == 0.5


def test_exposure_recommendation_is_bounded_and_explained():
    report = analyze(np.full((4, 4, 3), 0.1))
    rec = recommend(report)[0]
    assert -2 <= rec["suggested_stops"] <= 2
    assert "Median relative Y" in rec["explanation"]
    assert rec["source_modified"] is False


def test_invalid_color_space_is_rejected():
    with pytest.raises(ValueError, match="only sRGB"):
        analyze(np.zeros((2, 2, 3)), "rec2020")


def test_invalid_rgb_range_is_rejected():
    with pytest.raises(ValueError, match="normalized"):
        analyze(np.full((2, 2, 3), 2.0))


@pytest.mark.parametrize("a,b,expected", [
    ([50, 2.6772, -79.7751], [50, 0, -82.7485], 2.0425),
    ([50, 3.1571, -77.2803], [50, 0, -82.7485], 2.8615),
    ([50, 2.8361, -74.0200], [50, 0, -82.7485], 3.4412),
    ([50, -1.3802, -84.2814], [50, 0, -82.7485], 1.0000),
    ([50, 0, 0], [50, -1, 2], 2.3669),
])
def test_ciede2000_matches_published_sharma_reference_pairs(a, b, expected):
    assert float(delta_e_2000(np.array(a), np.array(b))) == pytest.approx(expected, abs=0.00005)
    assert float(delta_e_2000(np.array(a), np.array(a))) == pytest.approx(0.0, abs=1e-12)


def test_lut_identity_is_identity_at_nodes_and_interior():
    table = generate_lut(GradeSettings(), size=9)
    points = np.array([[0, 0, 0], [1, 0.5, 0.25], [0.13, 0.71, 0.42]], dtype=float)
    assert np.allclose(apply_lut(points, table), points, atol=1e-12)


def test_lut_tracks_linear_light_exposure_and_reports_clipping():
    settings = GradeSettings(exposure_stops=1)
    source = np.array([[0.18, 0.18, 0.18], [1.0, 0.5, 0.5]])
    direct, clipped = grade_rgb(source, settings)
    assert np.allclose(direct[0], direct[0, 0])
    assert clipped.tolist() == [False, True]
    table = generate_lut(settings, size=33)
    assert np.allclose(apply_lut(source, table), direct, atol=0.001)


def test_cube_file_is_reproducible_and_has_declared_srgb_domain(tmp_path):
    path = tmp_path / "grade.cube"
    first = write_cube(path, GradeSettings(exposure_stops=0.5), size=3)
    content_a = path.read_text(encoding="ascii")
    second = write_cube(path, GradeSettings(exposure_stops=0.5), size=3)
    assert content_a == path.read_text(encoding="ascii")
    assert first == second
    assert "LUT_3D_SIZE 3" in content_a
    assert content_a.count("\n") == 3**3 + 6
    assert np.allclose(read_cube(path), generate_lut(GradeSettings(exposure_stops=0.5), size=3), atol=5e-10)


def test_validation_reports_delta_e_against_matched_reference_patches():
    settings = GradeSettings(exposure_stops=0.25, red_gain=1.01, blue_gain=0.99)
    source = np.array([[0.18, 0.18, 0.18], [0.7, 0.32, 0.16], [0.1, 0.3, 0.65]])
    reference, _ = grade_rgb(source, settings)
    table = generate_lut(settings, size=33)
    report = validate_patches(source, reference, table, ["neutral", "warm", "blue"])
    assert report["summary"]["patch_count"] == 3
    assert report["summary"]["max_delta_e_2000"] < 0.05
    assert report["patches"][1]["id"] == "warm"


def test_controlled_chart_fixture_validates_identity_lut():
    import csv
    from pathlib import Path
    fixture = Path(__file__).parent / "fixtures" / "controlled_srgb_chart.csv"
    with fixture.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    source = [[float(row[f"input_{c}"]) for c in "rgb"] for row in rows]
    reference = [[float(row[f"reference_{c}"]) for c in "rgb"] for row in rows]
    report = validate_patches(source, reference, generate_lut(size=17), [row["id"] for row in rows])
    assert report["summary"]["patch_count"] == 8
    assert report["summary"]["max_delta_e_2000"] < 1e-10


def test_scene_analysis_requires_linear_working_space_and_reports_clipping_unknown():
    scene = np.full((8, 8, 3), 0.18)
    with pytest.raises(ValueError, match="linear-srgb-d65"):
        analyze_scene_linear(scene, "srgb")
    result = analyze_scene_linear(scene)
    assert result["input"]["scene_referred"] is True
    assert "unknown" in result["measurements"]["sensor_or_codec_clipping"]


def test_auto_decisions_abstain_on_exposure_without_gray_anchor():
    scene = np.full((8, 8, 3), 0.18)
    decision = decide_grade(scene)
    assert decision["decisions"]["exposure"]["status"] == "abstained"
    assert decision["grade_parameters"]["exposure_stops"] == 0.0
    assert decision["decisions"]["white_balance"]["confidence"] <= 0.35


def test_explicit_gray_anchor_produces_explainable_exposure_and_lut(tmp_path):
    scene = np.full((8, 8, 3), 0.09)
    anchor = np.ones((8, 8), dtype=bool)
    neutral = np.ones((8, 8), dtype=bool)
    original = scene.copy()
    decision = decide_grade(scene, neutral_mask=neutral, exposure_anchor_mask=anchor)
    assert decision["decisions"]["exposure"]["stops"] == pytest.approx(1.0)
    assert decision["decisions"]["exposure"]["confidence"] > 0.9
    assert "user-marked" in decision["decisions"]["exposure"]["explanation"]
    path = tmp_path / "auto.cube"
    metadata = write_decision_lut(str(path), decision, size=9)
    assert path.exists() and metadata["decision_status"] == decision["status"]
    assert np.array_equal(scene, original)


def test_white_balance_equalizes_marked_neutral_and_reports_nonprobability_confidence():
    scene = np.broadcast_to(np.array([0.12, 0.09, 0.06]), (8, 8, 3)).copy()
    decision = decide_grade(scene, neutral_mask=np.ones((8, 8), dtype=bool))
    gains = decision["decisions"]["white_balance"]["linear_rgb_gains"]
    corrected = scene * np.array([gains["red"], gains["green"], gains["blue"]])
    assert np.allclose(corrected[..., 0], corrected[..., 1])
    assert np.allclose(corrected[..., 1], corrected[..., 2])
    assert np.prod(list(gains.values())) == pytest.approx(1.0)
    assert decision["decisions"]["white_balance"]["confidence"] <= 0.9
    assert decision["decisions"]["white_balance"]["confidence_is_probability"] is False
    assert decision["decisions"]["white_balance"]["confidence_basis"]["evidence"] == "user-marked neutral region"


def test_exposure_targets_gray_anchor_after_white_balance():
    scene = np.broadcast_to(np.array([0.072, 0.09, 0.108]), (8, 8, 3)).copy()
    mask = np.ones((8, 8), dtype=bool)
    decision = decide_grade(scene, neutral_mask=mask, exposure_anchor_mask=mask)
    params = decision["grade_parameters"]
    gains = params["linear_rgb_diagonal_gains"]
    corrected = scene * np.array([gains["red"], gains["green"], gains["blue"]])
    corrected_y = linear_to_xyz(corrected)[..., 1] * (2.0 ** params["exposure_stops"])
    assert float(np.median(corrected_y)) == pytest.approx(0.18, abs=1e-12)
    assert "After applying the stated white-balance gains" in decision["decisions"]["exposure"]["explanation"]


@pytest.mark.parametrize("mask", [np.zeros((4, 4), dtype=bool), np.ones((2, 2), dtype=bool)])
def test_empty_or_mismatched_masks_are_rejected(mask):
    scene = np.full((4, 4, 3), 0.18)
    with pytest.raises(ValueError, match="mask"):
        decide_grade(scene, neutral_mask=mask)


@pytest.mark.parametrize("bad_scene", [
    np.zeros((4, 4), dtype=float),
    np.full((4, 4, 3), np.nan),
])
def test_scene_analysis_rejects_invalid_shapes_and_nonfinite_data(bad_scene):
    with pytest.raises(ValueError):
        analyze_scene_linear(bad_scene)


def test_exposure_confidence_and_adjustment_are_bounded():
    scene = np.full((8, 8, 3), 1e-6)
    decision = decide_grade(scene, exposure_anchor_mask=np.ones((8, 8), dtype=bool))
    exposure = decision["decisions"]["exposure"]
    assert exposure["stops"] == 4.0
    assert 0.0 <= exposure["confidence"] <= 0.95
    assert exposure["confidence_is_probability"] is False


def test_reference_fit_reduces_error_using_declared_neutral_patches():
    target_linear = np.array([[0.18, 0.18, 0.18], [0.4, 0.4, 0.4], [0.65, 0.65, 0.65]])
    cast = np.array([0.78, 1.18, 1.08])
    source = linear_to_srgb(target_linear * cast)
    target = linear_to_srgb(target_linear)
    report = fit_reference_grade(source, target, np.array([True, True, True]))
    assert report["comparison"]["graded_mean_delta_e_2000"] < report["comparison"]["baseline_mean_delta_e_2000"]
    assert report["evidence"]["neutral_patch_count"] == 3
    assert report["source_modified"] is False


def test_reference_fit_requires_three_neutral_patches():
    values = np.full((2, 3), 0.4)
    with pytest.raises(ValueError, match="three"):
        fit_reference_grade(values, values, np.array([True, True]))


def test_reference_fit_rejects_nonfinite_and_out_of_range_patches():
    values = np.full((3, 3), 0.4)
    mask = np.ones(3, dtype=bool)
    with pytest.raises(ValueError, match="finite"):
        fit_reference_grade(values, np.full((3, 3), np.nan), mask)
    with pytest.raises(ValueError, match="normalized sRGB"):
        fit_reference_grade(values * 3, values, mask)


def test_ocio_missing_optional_dependency_has_actionable_error(monkeypatch):
    import builtins
    from chroma_ai.ocio import OCIOColorTransform
    original_import = builtins.__import__
    def blocked(name, *args, **kwargs):
        if name == "PyOpenColorIO":
            raise ImportError("blocked for test")
        return original_import(name, *args, **kwargs)
    monkeypatch.setattr(builtins, "__import__", blocked)
    with pytest.raises(RuntimeError, match="install chroma-ai\\[ocio\\]"):
        OCIOColorTransform.from_config("missing.ocio", "camera log", "linear-srgb-d65")
