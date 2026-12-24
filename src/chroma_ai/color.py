"""Small, explicit sRGB color transforms (D65 reference white)."""
import numpy as np

SRGB_TO_XYZ = np.array([[0.4124564, 0.3575761, 0.1804375],
                        [0.2126729, 0.7151522, 0.0721750],
                        [0.0193339, 0.1191920, 0.9503041]], dtype=np.float64)
D65 = np.array([0.95047, 1.0, 1.08883], dtype=np.float64)


def srgb_to_linear(rgb: np.ndarray) -> np.ndarray:
    """Decode normalized sRGB code values to linear-light RGB."""
    a = np.asarray(rgb, dtype=np.float64)
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(rgb: np.ndarray) -> np.ndarray:
    """Encode linear-light RGB as sRGB code values (without gamut clipping)."""
    a = np.asarray(rgb, dtype=np.float64)
    positive = np.maximum(a, 0.0)
    return np.where(a <= 0.0031308, 12.92 * a, 1.055 * positive ** (1 / 2.4) - 0.055)


def linear_to_xyz(rgb: np.ndarray) -> np.ndarray:
    return np.asarray(rgb, dtype=np.float64) @ SRGB_TO_XYZ.T


def xyz_to_lab(xyz: np.ndarray, white_xyz: np.ndarray = D65) -> np.ndarray:
    """Convert XYZ to CIE Lab using the declared reference white (same XYZ scale)."""
    values = np.asarray(xyz, dtype=np.float64)
    white = np.asarray(white_xyz, dtype=np.float64)
    if values.shape[-1] != 3 or white.shape != (3,) or not np.isfinite(values).all() or not np.isfinite(white).all() or np.any(white <= 0):
        raise ValueError("XYZ and reference white must be finite triples with positive white components")
    t = values / white
    d = 6 / 29
    f = np.where(t > d**3, np.cbrt(t), t / (3 * d**2) + 4 / 29)
    x, y, z = np.moveaxis(f, -1, 0)
    return np.stack([116 * y - 16, 500 * (x - y), 200 * (y - z)], axis=-1)


def rgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    return xyz_to_lab(linear_to_xyz(srgb_to_linear(rgb)))
