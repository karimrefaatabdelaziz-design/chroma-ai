import numpy as np
import pytest
from chroma_ai.analysis import analyze
from chroma_ai.recommendations import recommend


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
