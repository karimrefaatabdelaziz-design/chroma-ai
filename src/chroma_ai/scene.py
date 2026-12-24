"""Scene-referred analysis for explicitly declared linear-sRGB D65 arrays."""
import numpy as np
from .color import linear_to_xyz, xyz_to_lab


def _stats(values: np.ndarray) -> dict:
    return {"mean": float(np.mean(values)), "median": float(np.median(values)),
            "p01": float(np.percentile(values, 1)), "p05": float(np.percentile(values, 5)),
            "p50": float(np.percentile(values, 50)), "p95": float(np.percentile(values, 95)),
            "p99": float(np.percentile(values, 99))}


def analyze_scene_linear(rgb: np.ndarray, working_space: str = "linear-srgb-d65") -> dict:
    """Analyze scene-linear samples; do not pass display-encoded sRGB or log values."""
    if working_space != "linear-srgb-d65":
        raise ValueError("v0.3 analysis requires explicitly transformed linear-srgb-d65 values")
    image = np.asarray(rgb, dtype=float)
    if image.ndim != 3 or image.shape[-1] != 3 or not image.size:
        raise ValueError("expected a non-empty HxWx3 scene-linear RGB image")
    if not np.isfinite(image).all():
        raise ValueError("scene-linear RGB values must be finite")
    y = linear_to_xyz(image)[..., 1]
    positive_y = y[y > 0]
    if not positive_y.size:
        raise ValueError("scene has no positive luminance samples")
    lab = xyz_to_lab(linear_to_xyz(image))
    chroma = np.hypot(lab[..., 1], lab[..., 2])
    candidate = (chroma <= 5.0) & (y >= 0.02) & (y <= 0.85)
    p01, p99 = np.percentile(positive_y, [1, 99])
    dynamic_range = float(np.log2(p99 / p01)) if p01 > 0 else None
    return {"schema_version": "1.0", "input": {"working_space": working_space,
            "reference_white": "D65", "transfer": "linear", "scene_referred": True,
            "raw_or_log_decoded_by_chroma": False},
            "measurements": {"relative_luminance_y": _stats(y),
                "p01_to_p99_dynamic_range_stops": dynamic_range,
                "median_lab_chroma_cstar": float(np.median(chroma)),
                "p95_lab_chroma_cstar": float(np.percentile(chroma, 95)),
                "automatic_neutral_candidate_fraction": float(np.mean(candidate)),
                "luminance_above_one_fraction": float(np.mean(y > 1.0)),
                "sensor_or_codec_clipping": "unknown without decoder metadata or source-code-value evidence"}}
