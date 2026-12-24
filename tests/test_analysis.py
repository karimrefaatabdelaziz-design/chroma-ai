import numpy as np
import pytest
from chroma_ai.analysis import analyze
from chroma_ai.recommendations import recommend
from chroma_ai.lut import GradeSettings, apply_lut, generate_lut, grade_rgb, read_cube, write_cube
from chroma_ai.validation import delta_e_2000, validate_patches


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
