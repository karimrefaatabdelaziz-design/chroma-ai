"""ColorChecker Classic 24 detection, robust sampling, and colorimetric comparison.

Image values are kept in their supplied encoding. Sampling is geometry only; this
module does not decode camera RAW/LOG or infer a camera input transform.
"""
from __future__ import annotations

import math
import numpy as np

from .color import D65, linear_to_xyz, srgb_to_linear, xyz_to_lab
from .validation import delta_e_2000


PATCH_IDS = (
    "dark_skin", "light_skin", "blue_sky", "foliage", "blue_flower", "bluish_green",
    "orange", "purplish_blue", "moderate_red", "purple", "yellow_green", "orange_yellow",
    "blue", "green", "red", "yellow", "magenta", "cyan",
    "white", "neutral_8", "neutral_6_5", "neutral_5", "neutral_3_5", "black",
)


def _homography(corners: np.ndarray) -> np.ndarray:
    """Map canonical chart coordinates (0..6, 0..4) into image coordinates."""
    destination = np.asarray([[0, 0], [6, 0], [6, 4], [0, 4]], dtype=float)
    rows = []
    values = []
    for (u, v), (x, y) in zip(destination, corners):
        rows.extend(([u, v, 1, 0, 0, 0, -u * x, -v * x],
                     [0, 0, 0, u, v, 1, -u * y, -v * y]))
        values.extend((x, y))
    h = np.linalg.solve(np.asarray(rows), np.asarray(values))
    return np.append(h, 1.0).reshape(3, 3)


def extract_colorchecker24(image: np.ndarray, corners: np.ndarray, *,
                           patch_inset: float = 0.20, samples_per_axis: int = 12,
                           clip_ceiling: float | None = None, outlier_mad: float = 4.5,
                           minimum_samples: int = 12, allow_partial: bool = False) -> dict:
    """Sample all 24 patches from TL, TR, BR, BL chart corners.

    Samples only the central patch interior. Values at/above `clip_ceiling` are
    rejected, then per-channel median/MAD filtering rejects isolated outliers.
    The returned patch values are channel medians in the input's original scale.
    """
    pixels = np.asarray(image)
    points = np.asarray(corners, dtype=float)
    if pixels.ndim != 3 or pixels.shape[2] != 3 or not pixels.size:
        raise ValueError("image must be a non-empty HxWx3 array")
    if not np.isfinite(pixels).all() or np.any(pixels < 0):
        raise ValueError("image values must be finite and non-negative")
    if points.shape != (4, 2) or not np.isfinite(points).all():
        raise ValueError("corners must be four finite (x, y) points in TL,TR,BR,BL order")
    edges = np.roll(points, -1, axis=0) - points
    following = np.roll(edges, -1, axis=0)
    turns = edges[:, 0] * following[:, 1] - edges[:, 1] * following[:, 0]
    if np.any(np.abs(turns) < 1e-8) or not (np.all(turns > 0) or np.all(turns < 0)):
        raise ValueError("chart corners must form a non-degenerate convex quadrilateral")
    if not 0 < patch_inset < 0.5 or samples_per_axis < 2 or minimum_samples < 1:
        raise ValueError("patch_inset, samples_per_axis, and minimum_samples are invalid")
    if not np.isfinite(outlier_mad) or outlier_mad <= 0:
        raise ValueError("outlier_mad must be finite and positive")
    if clip_ceiling is not None and (not np.isfinite(clip_ceiling) or clip_ceiling <= 0):
        raise ValueError("clip_ceiling must be finite and positive")
    height, width = pixels.shape[:2]
    if np.any(points[:, 0] < 0) or np.any(points[:, 0] > width - 1) or np.any(points[:, 1] < 0) or np.any(points[:, 1] > height - 1):
        raise ValueError("all chart corners must lie inside the image")

    homography = _homography(points)
    inner = np.linspace(patch_inset, 1.0 - patch_inset, samples_per_axis)
    values = []
    quality = []
    for row in range(4):
        for column in range(6):
            u, v = np.meshgrid(column + inner, row + inner)
            coordinates = np.stack((u.ravel(), v.ravel(), np.ones(u.size)), axis=0)
            mapped = homography @ coordinates
            x = np.rint(mapped[0] / mapped[2]).astype(int)
            y = np.rint(mapped[1] / mapped[2]).astype(int)
            sample = pixels[y, x].astype(np.float64)
            finite = np.isfinite(sample).all(axis=1)
            clipped = np.zeros(len(sample), dtype=bool) if clip_ceiling is None else np.any(sample >= clip_ceiling, axis=1)
            candidates = sample[finite & ~clipped]
            patch_id = PATCH_IDS[row * 6 + column]
            if len(candidates) < minimum_samples:
                if not allow_partial:
                    raise ValueError(f"patch {patch_id} has too few usable interior samples")
                values.append(np.full(3, np.nan))
                quality.append({"patch_id": patch_id, "candidate_samples": int(len(candidates)),
                                "retained_samples": 0, "clipped_samples": int(np.count_nonzero(clipped)),
                                "outlier_samples": 0, "rejected_fraction": 1.0,
                                "failure": "too_few_usable_interior_samples"})
                continue
            median = np.median(candidates, axis=0)
            mad = np.median(np.abs(candidates - median), axis=0)
            # A scale-relative floor lets a perfectly uniform patch retain its samples.
            tolerance = outlier_mad * 1.4826 * np.maximum(mad, np.maximum(np.abs(median), 1.0) * 1e-9)
            keep = np.all(np.abs(candidates - median) <= tolerance, axis=1)
            kept = candidates[keep]
            if len(kept) < minimum_samples:
                if not allow_partial:
                    raise ValueError(f"patch {patch_id} has too few samples after outlier rejection")
                values.append(np.full(3, np.nan))
                quality.append({"patch_id": patch_id, "candidate_samples": int(len(candidates)),
                                "retained_samples": int(len(kept)), "clipped_samples": int(np.count_nonzero(clipped)),
                                "outlier_samples": int(len(candidates) - len(kept)),
                                "rejected_fraction": float(1.0 - len(kept) / len(sample)),
                                "failure": "too_few_samples_after_outlier_rejection"})
                continue
            values.append(np.median(kept, axis=0))
            quality.append({"patch_id": PATCH_IDS[row * 6 + column], "candidate_samples": int(len(candidates)),
                            "retained_samples": int(len(kept)), "clipped_samples": int(np.count_nonzero(clipped)),
                            "outlier_samples": int(len(candidates) - len(kept)),
                            "rejected_fraction": float(1.0 - len(kept) / len(sample))})
    return {"patch_ids": list(PATCH_IDS), "patch_values": np.asarray(values), "patch_quality": quality,
            "failed_patch_ids": [item["patch_id"] for item in quality if item.get("failure")],
            "sampling": {"method": "perspective-warped central interior; median after channelwise MAD filtering",
                         "corner_order": "top-left, top-right, bottom-right, bottom-left",
                         "patch_inset_fraction": float(patch_inset), "samples_per_patch": samples_per_axis ** 2,
                         "clip_ceiling": clip_ceiling, "input_scale_preserved": True}}


def detect_colorchecker24(image: np.ndarray, *, preview_ceiling: float | None = None) -> dict:
    """Detect Classic 24 chart corners using OpenCV's non-neural MCC detector."""
    try:
        import cv2
    except ImportError as error:
        raise RuntimeError("automatic chart detection requires `pip install chroma-ai[chart]`") from error
    if not hasattr(cv2, "mcc") or not hasattr(cv2.mcc, "CCheckerDetector"):
        raise RuntimeError("installed OpenCV build lacks the contrib mcc module; install chroma-ai[chart]")
    pixels = np.asarray(image)
    if pixels.ndim != 3 or pixels.shape[2] != 3 or not np.isfinite(pixels).all():
        raise ValueError("image must be finite HxWx3 RGB")
    ceiling = float(preview_ceiling) if preview_ceiling is not None else (
        float(np.iinfo(pixels.dtype).max) if np.issubdtype(pixels.dtype, np.integer) else 1.0)
    if not np.isfinite(ceiling) or ceiling <= 0:
        raise ValueError("preview_ceiling must be finite and positive")
    preview = np.rint(np.clip(pixels.astype(float) / ceiling, 0, 1) * 255).astype(np.uint8)
    bgr = np.ascontiguousarray(preview[..., ::-1])
    detector = cv2.mcc.CCheckerDetector.create()
    found = detector.process(bgr, cv2.mcc.MCC24, 1)
    if not found:
        raise ValueError("no ColorChecker Classic 24 chart detected")
    checker = detector.getBestColorChecker()
    box = np.asarray(checker.getBox(), dtype=float).reshape(-1, 2)
    if box.shape != (4, 2):
        raise ValueError("OpenCV returned an unexpected chart corner shape")
    # OpenCV MCC's chart box is ordered for its canonical 6x4 chart model.
    return {"corners": box, "detector": "OpenCV contrib mcc CCheckerDetector (MCC24)",
            "opencv_version": str(cv2.__version__), "preview_only": True,
            "preview_ceiling": ceiling, "source_values_modified": False}


def _rgb_to_xyz(rgb: np.ndarray, encoding: str) -> np.ndarray:
    if encoding == "srgb-d65":
        return linear_to_xyz(srgb_to_linear(rgb))
    if encoding == "linear-srgb-d65":
        return linear_to_xyz(rgb)
    raise ValueError("encoding must be srgb-d65 or linear-srgb-d65; camera RGB needs an explicit input transform")


def compare_patch_xyz(measured_xyz: np.ndarray, reference_xyz: np.ndarray, *,
                      reference_white_xyz: np.ndarray, illuminant: str, observer: str,
                      patch_ids: list[str] | None = None, provenance: str) -> dict:
    """Compare matched XYZ under explicitly shared observer/illuminant conditions."""
    measured = np.asarray(measured_xyz, dtype=float)
    reference = np.asarray(reference_xyz, dtype=float)
    white = np.asarray(reference_white_xyz, dtype=float)
    if measured.ndim != 2 or measured.shape[1] != 3 or reference.shape != measured.shape or not len(measured):
        raise ValueError("measured_xyz and reference_xyz must be matching non-empty Nx3 arrays")
    if white.shape != (3,) or not np.isfinite(white).all() or np.any(white <= 0):
        raise ValueError("reference_white_xyz must be a finite positive XYZ triple")
    if not np.isfinite(measured).all() or not np.isfinite(reference).all() or np.any(measured < 0) or np.any(reference < 0):
        raise ValueError("XYZ values must be finite and non-negative")
    if not illuminant.strip() or not observer.strip() or not provenance.strip():
        raise ValueError("illuminant, observer, and reference provenance are required")
    if patch_ids is not None and len(patch_ids) != len(measured):
        raise ValueError("patch_ids length must match patch count")
    lab_measured = xyz_to_lab(measured, white_xyz=white)
    lab_reference = xyz_to_lab(reference, white_xyz=white)
    de00 = delta_e_2000(lab_measured, lab_reference)
    de76 = np.linalg.norm(lab_measured - lab_reference, axis=1)
    ids = patch_ids or [str(index + 1) for index in range(len(measured))]
    measured_sum = np.sum(measured, axis=1)
    reference_sum = np.sum(reference, axis=1)
    valid_chromaticity = (measured_sum > 0) & (reference_sum > 0)
    measured_xy = np.divide(measured[:, :2], measured_sum[:, None], out=np.full((len(measured), 2), np.nan),
                            where=measured_sum[:, None] > 0)
    reference_xy = np.divide(reference[:, :2], reference_sum[:, None], out=np.full((len(reference), 2), np.nan),
                             where=reference_sum[:, None] > 0)
    delta_xy = np.linalg.norm(measured_xy - reference_xy, axis=1)
    neutral_indices = [index for index, patch_id in enumerate(ids) if patch_id in PATCH_IDS[18:]]
    neutral_valid = np.asarray([index for index in neutral_indices if measured[index, 1] > 0 and reference[index, 1] > 0], dtype=int)
    white_balance = {"status": "unavailable", "reason": "no positive standard neutral-patch IDs were supplied"}
    tonal = {"status": "unavailable", "reason": "no positive standard neutral-patch IDs were supplied"}
    if len(neutral_valid):
        m = measured[neutral_valid]
        r = reference[neutral_valid]
        m_sum, r_sum = np.sum(m, axis=1), np.sum(r, axis=1)
        m_u = np.divide(4 * m[:, 0], m[:, 0] + 15 * m[:, 1] + 3 * m[:, 2])
        m_v = np.divide(9 * m[:, 1], m[:, 0] + 15 * m[:, 1] + 3 * m[:, 2])
        r_u = np.divide(4 * r[:, 0], r[:, 0] + 15 * r[:, 1] + 3 * r[:, 2])
        r_v = np.divide(9 * r[:, 1], r[:, 0] + 15 * r[:, 1] + 3 * r[:, 2])
        duv76 = np.hypot(m_u - r_u, m_v - r_v)
        stops = np.log2(m[:, 1] / r[:, 1])
        white_balance = {"status": "measured", "metric": "CIE 1976 u'v' distance on matched neutral patches",
                         "mean_delta_uv_1976": float(np.mean(duv76)), "median_delta_uv_1976": float(np.median(duv76)),
                         "patch_count": int(len(neutral_valid)),
                         "interpretation": "chart neutral chromaticity deviation from supplied reference; not an illuminant estimate"}
        tonal = {"status": "measured", "neutral_exposure_deviation_stops": float(np.median(stops)),
                 "mean_absolute_neutral_exposure_deviation_stops": float(np.mean(np.abs(stops))),
                 "neutral_patch_y_measured": m[:, 1].tolist(), "neutral_patch_y_reference": r[:, 1].tolist(),
                 "patch_count": int(len(neutral_valid)), "interpretation": "relative Y response against supplied reference under the declared transform/conditions"}
        if len(neutral_valid) >= 3 and np.ptp(np.log2(r[:, 1])) > 1e-8:
            slope, intercept = np.polyfit(np.log2(r[:, 1]), np.log2(m[:, 1]), 1)
            tonal["log2_y_response_slope"] = float(slope)
            tonal["log2_y_response_intercept"] = float(intercept)
    chromaticity = {"method": "CIE xy from XYZ", "valid_patch_count": int(np.count_nonzero(valid_chromaticity)),
                    "mean_delta_xy": float(np.mean(delta_xy[valid_chromaticity])) if np.any(valid_chromaticity) else None,
                    "p95_delta_xy": float(np.percentile(delta_xy[valid_chromaticity], 95)) if np.any(valid_chromaticity) else None,
                    "patches": [{"id": str(patch_id),
                                 "measured_xy": measured_xy[index].tolist() if valid_chromaticity[index] else None,
                                 "reference_xy": reference_xy[index].tolist() if valid_chromaticity[index] else None,
                                 "delta_xy": float(delta_xy[index]) if valid_chromaticity[index] else None}
                                for index, patch_id in enumerate(ids)]}
    return {"metric": "CIEDE2000", "parametric_factors": {"kL": 1, "kC": 1, "kH": 1},
            "lab_reference_white_xyz": white.tolist(), "illuminant": illuminant, "observer": observer,
            "reference_provenance": provenance, "same_colorimetric_conditions_declared": True,
            "patch_count": int(len(measured)), "mean_delta_e_2000": float(np.mean(de00)),
            "median_delta_e_2000": float(np.median(de00)), "p95_delta_e_2000": float(np.percentile(de00, 95)),
            "max_delta_e_2000": float(np.max(de00)),
            "chromaticity": chromaticity, "white_balance_error": white_balance, "tonal_response": tonal,
            "patches": [{"id": str(patch_id), "delta_e_2000": float(delta), "delta_e_76": float(delta76)}
                        for patch_id, delta, delta76 in zip(ids, de00, de76)]}


def compare_rgb_patches(measured_rgb: np.ndarray, reference_xyz: np.ndarray, *, encoding: str,
                        reference_white_xyz: np.ndarray = D65, illuminant: str = "CIE D65",
                        observer: str = "CIE 1931 2 degree", patch_ids: list[str] | None = None,
                        provenance: str) -> dict:
    """Convert declared sRGB/linear-sRGB patch observations to XYZ and compare."""
    measured = np.asarray(measured_rgb, dtype=float)
    if measured.ndim != 2 or measured.shape[1] != 3 or not np.isfinite(measured).all():
        raise ValueError("measured_rgb must be a finite Nx3 array")
    if np.any(measured < 0) or np.any(measured > 1):
        raise ValueError("measured RGB values must be normalized to [0, 1]")
    if illuminant.strip().casefold() != "cie d65" or observer.strip().casefold() != "cie 1931 2 degree":
        raise ValueError("the implemented sRGB-to-XYZ matrix is CIE D65 / CIE 1931 2 degree only")
    if not np.allclose(np.asarray(reference_white_xyz, dtype=float), D65, atol=5e-4):
        raise ValueError("sRGB-D65 observations require the CIE D65 reference white")
    return compare_patch_xyz(_rgb_to_xyz(measured, encoding), reference_xyz,
                             reference_white_xyz=reference_white_xyz, illuminant=illuminant,
                             observer=observer, patch_ids=patch_ids, provenance=provenance)


def patch_diagnostics(measured_rgb: np.ndarray, *, encoding: str) -> dict:
    """Summarize six neutral patches without treating them as verified white balance."""
    values = np.asarray(measured_rgb, dtype=float)
    if values.shape != (24, 3) or not np.isfinite(values).all():
        raise ValueError("measured_rgb must contain 24 finite RGB triples")
    linear = srgb_to_linear(values) if encoding == "srgb-d65" else values if encoding == "linear-srgb-d65" else None
    if linear is None:
        raise ValueError("encoding must be srgb-d65 or linear-srgb-d65")
    neutral = linear[18:24]
    geometric = np.exp(np.mean(np.log(np.maximum(neutral, 1e-12)), axis=1))
    channel_error_percent = (neutral / geometric[:, None] - 1.0) * 100.0
    y = linear_to_xyz(neutral)[:, 1]
    y_order = np.diff(y)
    return {"neutral_patch_ids": list(PATCH_IDS[18:24]),
            "white_balance_proxy": {"method": "neutral-patch linear RGB channel deviation from geometric mean",
                "mean_absolute_channel_error_percent": float(np.mean(np.abs(channel_error_percent))),
                "per_patch_channel_error_percent": channel_error_percent.tolist(),
                "interpretation": "diagnostic only; chart batch, illuminant, and color transform affect these values"},
            "tonal_response": {"neutral_patch_relative_y": y.tolist(),
                "monotonicity_violations": int(np.count_nonzero(y_order > 0)),
                "dynamic_range_stops": float(math.log2(float(np.max(y)) / float(np.min(y)))) if np.min(y) > 0 else None,
                "interpretation": "measured output response across the six neutral chart patches; not scene exposure or sensor clipping"}}
