"""Explainable technical grading decisions for explicitly scene-linear inputs."""
import math
import numpy as np
from .color import srgb_to_linear, linear_to_xyz, xyz_to_lab
from .lut import GradeSettings, generate_lut, write_cube
from .scene import analyze_scene_linear
from .validation import validate_patches


def _mask_pixels(image: np.ndarray, mask: np.ndarray, label: str) -> np.ndarray:
    value = np.asarray(mask, dtype=bool)
    if value.shape != image.shape[:2] or not np.any(value):
        raise ValueError(f"{label} must be a non-empty HxW mask matching the image")
    return image[value]


def decide_grade(scene_linear_rgb: np.ndarray, *, neutral_mask: np.ndarray | None = None,
                 exposure_anchor_mask: np.ndarray | None = None,
                 reference_gray_y: float = 0.18) -> dict:
    """Derive technical adjustments from an explicit gray anchor and neutral evidence.

    Exposure abstains when there is no known gray anchor. Automatically found
    neutral candidates are capped at low confidence and cannot establish truth.
    """
    image = np.asarray(scene_linear_rgb, dtype=float)
    measured = analyze_scene_linear(image)
    if not np.isfinite(reference_gray_y) or reference_gray_y <= 0:
        raise ValueError("reference_gray_y must be finite and positive")
    y = linear_to_xyz(image)[..., 1]

    anchor = None
    if exposure_anchor_mask is not None:
        anchor = _mask_pixels(image, exposure_anchor_mask, "exposure_anchor_mask")

    exposure = {"status": "abstained", "stops": 0.0, "confidence": 0.0,
                "confidence_is_probability": False,
                "explanation": "No user-marked known gray exposure anchor was supplied; scene brightness alone does not determine correct exposure."}

    lab = xyz_to_lab(linear_to_xyz(image))
    chroma = np.hypot(lab[..., 1], lab[..., 2])
    y_image = linear_to_xyz(image)[..., 1]
    auto_neutral = (chroma <= 5.0) & (y_image >= 0.02) & (y_image <= 0.85)
    neutral_is_explicit = neutral_mask is not None
    if neutral_is_explicit:
        selected = _mask_pixels(image, neutral_mask, "neutral_mask")
    else:
        selected = image[auto_neutral]
    wb = {"status": "abstained", "linear_rgb_gains": {"red": 1.0, "green": 1.0, "blue": 1.0},
          "confidence": 0.0, "confidence_is_probability": False,
          "explanation": "No usable neutral evidence was available; channel gains remain identity."}
    if selected.size:
        selected_y = linear_to_xyz(selected)[..., 1]
        keep = selected_y > 1e-5
        selected = selected[keep]
        if selected.size:
            channel_medians = np.median(selected, axis=0)
            if np.all(channel_medians > 1e-8):
                geometric_mean = float(np.exp(np.mean(np.log(channel_medians))))
                gains = geometric_mean / channel_medians
                gains = np.clip(gains, 0.5, 2.0)
                neutral_lab = xyz_to_lab(linear_to_xyz(selected))
                neutral_chroma_median = float(np.median(np.hypot(neutral_lab[:, 1], neutral_lab[:, 2])))
                support = min(1.0, len(selected) / 64.0)
                score = min(0.9, 0.2 + 0.7 * support * math.exp(-neutral_chroma_median / 20.0))
                if not neutral_is_explicit:
                    score = min(0.35, score)
                gains_dict = {name: float(gain) for name, gain in zip(("red", "green", "blue"), gains)}
                evidence = "user-marked neutral region" if neutral_is_explicit else "automatically detected low-chroma candidates"
                wb = {"status": "recommended", "linear_rgb_gains": gains_dict,
                      "confidence": float(score), "confidence_is_probability": False,
                      "confidence_basis": {"evidence": evidence, "samples": int(len(selected)),
                          "median_candidate_lab_chroma": neutral_chroma_median,
                          "automatic_candidate_confidence_cap": 0.35 if not neutral_is_explicit else None},
                      "explanation": f"Equalizes median linear RGB in {evidence}, preserves geometric-mean channel level, and clamps each gain to [0.5, 2.0]."}

    if anchor is not None:
        gains_array = np.array([wb["linear_rgb_gains"][name] for name in ("red", "green", "blue")])
        anchor_y = linear_to_xyz(anchor * gains_array)[..., 1]
        anchor_y = anchor_y[anchor_y > 0]
        if not anchor_y.size:
            raise ValueError("exposure anchor has no positive luminance after white-balance gains")
        observed = float(np.median(anchor_y))
        raw_stops = math.log2(reference_gray_y / observed)
        stops = max(-4.0, min(4.0, raw_stops))
        log_y = np.log2(anchor_y)
        mad = float(np.median(np.abs(log_y - np.median(log_y))))
        support = min(1.0, len(anchor_y) / 64.0)
        confidence = min(0.95, 0.2 + 0.75 * support * math.exp(-mad / 0.25))
        exposure = {"status": "recommended", "stops": float(stops), "unclamped_stops": float(raw_stops),
                    "measured_anchor_relative_y_after_white_balance": observed,
                    "target_anchor_relative_y": float(reference_gray_y),
                    "confidence": float(confidence), "confidence_is_probability": False,
                    "confidence_basis": {"positive_samples": int(len(anchor_y)), "log_luminance_mad_stops": mad},
                    "explanation": f"After applying the stated white-balance gains, moves the user-marked gray anchor from median relative Y={observed:.6g} toward declared target Y={reference_gray_y:.6g}; clamped to ±4 stops."}

    gains = wb["linear_rgb_gains"]
    settings = GradeSettings(exposure["stops"], gains["red"], gains["green"], gains["blue"])
    return {"schema_version": "1.0", "status": "technical_normalization_decision",
            "input_contract": measured["input"], "scene_measurements": measured["measurements"],
            "decisions": {"exposure": exposure, "white_balance": wb},
            "grade_parameters": {"exposure_stops": settings.exposure_stops,
                "linear_rgb_diagonal_gains": {"red": settings.red_gain, "green": settings.green_gain, "blue": settings.blue_gain}},
            "creative_grading": {"applied": False, "reason": "No aesthetic target or creative look was specified."},
            "source_modified": False}


def fit_reference_grade(source_srgb: np.ndarray, reference_srgb: np.ndarray,
                        neutral_reference_mask: np.ndarray) -> dict:
    """Fit technical exposure/WB from matched chart patches marked neutral.

    This is reference-patch matching, not camera characterization. Reference
    provenance and transform validity remain the caller's responsibility.
    """
    source = np.asarray(source_srgb, dtype=float)
    target = np.asarray(reference_srgb, dtype=float)
    mask = np.asarray(neutral_reference_mask, dtype=bool)
    if source.ndim != 2 or source.shape[-1] != 3 or target.shape != source.shape:
        raise ValueError("source_srgb and reference_srgb must be matching Nx3 arrays")
    if mask.shape != (len(source),) or np.count_nonzero(mask) < 3:
        raise ValueError("at least three matched neutral reference patches are required")
    if (not np.isfinite(source).all() or not np.isfinite(target).all() or
            source.min() < 0 or target.min() < 0 or source.max() > 1 or target.max() > 1):
        raise ValueError("patch values must be finite normalized sRGB triples")
    src_l, dst_l = srgb_to_linear(source[mask]), srgb_to_linear(target[mask])
    reliable = (src_l > 1e-4) & (dst_l > 1e-4)
    ratios = np.where(reliable, dst_l / np.maximum(src_l, 1e-8), np.nan)
    channel_ratios = np.nanmedian(ratios, axis=0)
    if not np.isfinite(channel_ratios).all() or np.any(channel_ratios <= 0):
        raise ValueError("neutral reference patches do not contain usable per-channel evidence")
    channel_ratios /= np.exp(np.mean(np.log(channel_ratios)))
    channel_ratios = np.clip(channel_ratios, 0.5, 2.0)
    adjusted = src_l * channel_ratios
    source_y = linear_to_xyz(adjusted)[..., 1]
    target_y = linear_to_xyz(dst_l)[..., 1]
    valid_y = (source_y > 1e-8) & (target_y > 1e-8)
    if np.count_nonzero(valid_y) < 3:
        raise ValueError("neutral reference patches do not contain enough positive luminance samples")
    exposure = float(np.median(np.log2(target_y[valid_y] / source_y[valid_y])))
    exposure = max(-4.0, min(4.0, exposure))
    settings = GradeSettings(exposure, *[float(v) for v in channel_ratios])
    predicted_srgb = generate_lut(settings, size=65)
    from .lut import apply_lut
    before = generate_lut(GradeSettings(), size=2)
    before_validation = validate_patches(source, target, before)
    after_validation = validate_patches(source, target, predicted_srgb)
    gains = {name: float(v) for name, v in zip(("red", "green", "blue"), channel_ratios)}
    return {"schema_version": "1.0", "method": "median per-channel neutral-patch ratios; geometric-mean gain normalization; median luminance-ratio exposure",
            "settings": {"exposure_stops": settings.exposure_stops, "linear_rgb_diagonal_gains": gains},
            "evidence": {"neutral_patch_count": int(np.count_nonzero(mask)), "reference_space": "sRGB",
                "input_space": "sRGB", "reference_provenance": "caller supplied; not independently verified"},
            "comparison": {"baseline_mean_delta_e_2000": before_validation["summary"]["mean_delta_e_2000"],
                "graded_mean_delta_e_2000": after_validation["summary"]["mean_delta_e_2000"],
                "graded_p95_delta_e_2000": after_validation["summary"]["p95_delta_e_2000"]},
            "explanation": "Technical exposure and white balance were fitted from matched user-declared neutral patches. Colored-patch residuals remain validation evidence, not proof that camera characterization is correct.",
            "source_modified": False}


def write_decision_lut(path: str, decision: dict, size: int = 33) -> dict:
    """Bake a decision record into the existing reversible sRGB-domain LUT path."""
    params = decision["grade_parameters"]
    gains = params["linear_rgb_diagonal_gains"]
    settings = GradeSettings(params["exposure_stops"], gains["red"], gains["green"], gains["blue"])
    metadata = write_cube(path, settings, size)
    metadata["decision_status"] = decision["status"]
    metadata["decision_exposure_confidence"] = decision["decisions"]["exposure"]["confidence"]
    metadata["decision_white_balance_confidence"] = decision["decisions"]["white_balance"]["confidence"]
    return metadata
