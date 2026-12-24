"""Deterministic descriptive metrics; no source array is modified."""
import numpy as np
from .color import rgb_to_lab, srgb_to_linear, linear_to_xyz


def _stats(values: np.ndarray) -> dict:
    return {"mean": float(np.mean(values)), "median": float(np.median(values)),
            "p05": float(np.percentile(values, 5)), "p95": float(np.percentile(values, 95))}


def analyze(rgb: np.ndarray, color_space: str = "srgb", grid: int = 4) -> dict:
    """Analyze an HxWx3 normalized RGB array and return JSON-safe measurements."""
    if color_space.lower() != "srgb":
        raise ValueError("v0.1 implements only sRGB; convert input explicitly before analysis")
    image = np.asarray(rgb, dtype=np.float64)
    if image.ndim != 3 or image.shape[-1] != 3 or not image.size:
        raise ValueError("expected a non-empty HxWx3 RGB image")
    if not np.isfinite(image).all() or image.min() < 0 or image.max() > 1:
        raise ValueError("RGB values must be finite and normalized to [0, 1]")
    if grid < 1:
        raise ValueError("grid must be at least 1")

    linear = srgb_to_linear(image)
    xyz = linear_to_xyz(linear)
    y = xyz[..., 1]
    encoded_stats = {k: _stats(image[..., i]) for i, k in enumerate(("red", "green", "blue"))}
    linear_stats = {k: _stats(linear[..., i]) for i, k in enumerate(("red", "green", "blue"))}
    means = np.mean(linear, axis=(0, 1))
    green = max(float(means[1]), 1e-12)
    gains = {"red": float(means[1] / max(float(means[0]), 1e-12)),
             "green": 1.0, "blue": float(means[1] / max(float(means[2]), 1e-12))}

    # Broad warm-color candidate proxy, explicitly not a semantic skin detector.
    r, g, b = np.moveaxis(image, -1, 0)
    skin = (r > 0.35) & (r > g * 1.08) & (g > b * 1.03) & ((r - b) > 0.10)

    h, w = image.shape[:2]
    patches = []
    for yi in np.array_split(np.arange(h), min(grid, h)):
        for xi in np.array_split(np.arange(w), min(grid, w)):
            if len(yi) and len(xi):
                patches.append(np.mean(rgb_to_lab(image[np.ix_(yi, xi)]), axis=(0, 1)))
    patch_array = np.asarray(patches)
    center = np.mean(patch_array, axis=0)
    consistency = float(np.sqrt(np.mean(np.sum((patch_array - center) ** 2, axis=1))))

    return {
        "schema_version": "1.0",
        "input": {"width": int(w), "height": int(h), "color_space": "sRGB",
                  "transfer_function": "IEC 61966-2-1 sRGB EOTF", "reference_white": "D65",
                  "luminance_units": "relative Y (0-1)", "icc_profile_applied": False},
        "measurements": {
            "luminance": _stats(y),
            "highlights": {"fraction_above_0_99": float(np.mean(y >= 0.99)), "p95": float(np.percentile(y, 95))},
            "shadows": {"fraction_below_0_01": float(np.mean(y <= 0.01)), "p05": float(np.percentile(y, 5))},
            "channels": {"encoded_srgb": encoded_stats, "linear_rgb": linear_stats},
            "white_balance_estimate": {"method": "gray-world mean-linear-RGB", "diagonal_gains": gains,
                "confidence": "scene-dependent; not an illuminant measurement"},
            "skin_color_proxy": {"fraction_of_pixels": float(np.mean(skin)),
                "method": "broad warm encoded-RGB threshold", "confidence": "low; not semantic skin detection"},
            "spatial_color_consistency": {"grid": int(grid), "lab_patch_rms_delta_e76": consistency,
                "interpretation": "spatial patch variation; not a quality score"},
        },
    }
