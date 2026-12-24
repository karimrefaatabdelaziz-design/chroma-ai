"""Deterministic .cube LUT generation for explicit sRGB-domain grading controls.

This module does not decode camera RAW or LOG and does not implement camera IDTs.
"""
from dataclasses import dataclass
from pathlib import Path
import numpy as np
from .color import linear_to_srgb, srgb_to_linear


@dataclass(frozen=True)
class GradeSettings:
    """Linear-light exposure and diagonal RGB gains applied to sRGB input."""
    exposure_stops: float = 0.0
    red_gain: float = 1.0
    green_gain: float = 1.0
    blue_gain: float = 1.0

    def validate(self) -> None:
        values = (self.exposure_stops, self.red_gain, self.green_gain, self.blue_gain)
        if not all(np.isfinite(values)):
            raise ValueError("grade settings must be finite")
        if abs(self.exposure_stops) > 8:
            raise ValueError("exposure_stops must be within [-8, 8]")
        if any(g <= 0 or g > 16 for g in (self.red_gain, self.green_gain, self.blue_gain)):
            raise ValueError("channel gains must be in (0, 16]")


def grade_rgb(rgb: np.ndarray, settings: GradeSettings) -> tuple[np.ndarray, np.ndarray]:
    """Apply an explainable technical adjustment; return clipped RGB and clip mask."""
    settings.validate()
    source = np.asarray(rgb, dtype=np.float64)
    if source.shape[-1] != 3 or not np.isfinite(source).all() or source.min() < 0 or source.max() > 1:
        raise ValueError("RGB values must be finite, normalized sRGB in [0, 1]")
    gains = np.array([settings.red_gain, settings.green_gain, settings.blue_gain])
    adjusted_linear = srgb_to_linear(source) * (2.0 ** settings.exposure_stops) * gains
    preclip = linear_to_srgb(adjusted_linear)
    clipped = np.any((preclip < 0.0) | (preclip > 1.0), axis=-1)
    return np.clip(preclip, 0.0, 1.0), clipped


def generate_lut(settings: GradeSettings = GradeSettings(), size: int = 33) -> np.ndarray:
    """Return table shaped (blue, green, red, RGB); red is the fastest .cube axis."""
    settings.validate()
    if not 2 <= size <= 65:
        raise ValueError("LUT size must be between 2 and 65")
    axis = np.linspace(0.0, 1.0, size)
    b, g, r = np.meshgrid(axis, axis, axis, indexing="ij")
    samples = np.stack((r, g, b), axis=-1)
    return grade_rgb(samples, settings)[0]


def write_cube(path: str | Path, settings: GradeSettings = GradeSettings(), size: int = 33) -> dict:
    """Write a standard text .cube LUT and return reproducibility metadata."""
    table = generate_lut(settings, size)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    gains = (settings.red_gain, settings.green_gain, settings.blue_gain)
    with path.open("w", encoding="ascii", newline="\n") as stream:
        stream.write('TITLE "CHROMA AI sRGB technical grade v0.2"\n')
        stream.write(f"# input=sRGB; output=sRGB; linear-light exposure and diagonal gains; hard clip\n")
        stream.write(f"# exposure_stops={settings.exposure_stops:.8g}; gains={gains[0]:.8g},{gains[1]:.8g},{gains[2]:.8g}\n")
        stream.write(f"LUT_3D_SIZE {size}\nDOMAIN_MIN 0.0 0.0 0.0\nDOMAIN_MAX 1.0 1.0 1.0\n")
        for row in table.reshape(-1, 3):
            stream.write(f"{row[0]:.9f} {row[1]:.9f} {row[2]:.9f}\n")
    return {"path": str(path), "format": "IRIDAS .cube 3D LUT", "size": size,
            "input_color_space": "sRGB", "output_color_space": "sRGB",
            "technical_adjustments": {"exposure_stops": settings.exposure_stops,
                "linear_rgb_diagonal_gains": list(gains)},
            "out_of_gamut_policy": "hard clip to [0, 1]", "source_modified": False}


def read_cube(path: str | Path) -> np.ndarray:
    """Read a CHROMA-compatible .cube with a unit RGB domain."""
    size = None
    domain_min, domain_max = (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)
    rows = []
    for raw in Path(path).read_text(encoding="ascii").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("TITLE"):
            continue
        fields = line.split()
        if fields[0] == "LUT_3D_SIZE" and len(fields) == 2:
            size = int(fields[1])
        elif fields[0] == "DOMAIN_MIN" and len(fields) == 4:
            domain_min = tuple(map(float, fields[1:]))
        elif fields[0] == "DOMAIN_MAX" and len(fields) == 4:
            domain_max = tuple(map(float, fields[1:]))
        elif fields[0] == "LUT_1D_SIZE":
            raise ValueError("1D LUT sections are not supported")
        else:
            if len(fields) != 3:
                raise ValueError(f"invalid .cube data line: {raw}")
            rows.append(tuple(map(float, fields)))
    if size is None or not 2 <= size <= 65 or len(rows) != size ** 3:
        raise ValueError(".cube must declare LUT_3D_SIZE 2..65 and contain exactly N^3 RGB rows")
    if domain_min != (0.0, 0.0, 0.0) or domain_max != (1.0, 1.0, 1.0):
        raise ValueError("only the normalized [0, 1] RGB domain is supported")
    table = np.asarray(rows, dtype=float).reshape(size, size, size, 3)
    if not np.isfinite(table).all() or table.min() < 0 or table.max() > 1:
        raise ValueError(".cube data must be finite and within [0, 1]")
    return table


def apply_lut(rgb: np.ndarray, table: np.ndarray) -> np.ndarray:
    """Trilinearly sample a CHROMA table, preserving leading sample dimensions."""
    points = np.asarray(rgb, dtype=np.float64)
    if points.shape[-1] != 3 or not np.isfinite(points).all() or points.min() < 0 or points.max() > 1:
        raise ValueError("RGB values must be finite and normalized to [0, 1]")
    if table.ndim != 4 or table.shape[-1] != 3 or len(set(table.shape[:3])) != 1:
        raise ValueError("table must have shape (N, N, N, 3)")
    n = table.shape[0]
    pos = points * (n - 1)
    lo = np.floor(pos).astype(int)
    hi = np.minimum(lo + 1, n - 1)
    f = pos - lo
    # Table axes are [blue, green, red]; point components are [red, green, blue].
    out = np.zeros_like(points)
    for rb in (0, 1):
        for gb in (0, 1):
            for bb in (0, 1):
                ri = hi[..., 0] if rb else lo[..., 0]
                gi = hi[..., 1] if gb else lo[..., 1]
                bi = hi[..., 2] if bb else lo[..., 2]
                weight = ((f[..., 0] if rb else 1 - f[..., 0]) *
                          (f[..., 1] if gb else 1 - f[..., 1]) *
                          (f[..., 2] if bb else 1 - f[..., 2]))
                out += table[bi, gi, ri] * weight[..., None]
    return out
