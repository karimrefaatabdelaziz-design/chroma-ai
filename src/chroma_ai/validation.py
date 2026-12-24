"""Objective patch comparison. Valid only for matched, declared sRGB references."""
import math
import numpy as np
from .color import rgb_to_lab
from .lut import apply_lut


def delta_e_2000(lab1: np.ndarray, lab2: np.ndarray) -> np.ndarray:
    """CIEDE2000 with kL=kC=kH=1; inputs are broadcastable Lab triples."""
    x = np.asarray(lab1, dtype=float)
    y = np.asarray(lab2, dtype=float)
    if x.shape[-1] != 3 or y.shape[-1] != 3 or not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError("Lab inputs must be finite triples")
    x, y = np.broadcast_arrays(x, y)
    result = np.empty(x.shape[:-1], dtype=float)
    for idx in np.ndindex(result.shape):
        L1, a1, b1 = x[idx]
        L2, a2, b2 = y[idx]
        C1, C2 = math.hypot(a1, b1), math.hypot(a2, b2)
        cb = (C1 + C2) / 2
        cb7 = cb ** 7
        G = 0.5 * (1 - math.sqrt(cb7 / (cb7 + 25 ** 7)))
        a1p, a2p = (1 + G) * a1, (1 + G) * a2
        C1p, C2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
        h1 = math.degrees(math.atan2(b1, a1p)) % 360 if C1p else 0.0
        h2 = math.degrees(math.atan2(b2, a2p)) % 360 if C2p else 0.0
        dL = L2 - L1
        dC = C2p - C1p
        if C1p * C2p == 0:
            dh = 0.0
        else:
            dh = h2 - h1
            if dh > 180: dh -= 360
            elif dh < -180: dh += 360
        dH = 2 * math.sqrt(C1p * C2p) * math.sin(math.radians(dh / 2))
        Lb = (L1 + L2) / 2
        Cbp = (C1p + C2p) / 2
        if C1p * C2p == 0:
            hb = h1 + h2
        elif abs(h1 - h2) <= 180:
            hb = (h1 + h2) / 2
        elif h1 + h2 < 360:
            hb = (h1 + h2 + 360) / 2
        else:
            hb = (h1 + h2 - 360) / 2
        T = (1 - 0.17 * math.cos(math.radians(hb - 30)) +
             0.24 * math.cos(math.radians(2 * hb)) +
             0.32 * math.cos(math.radians(3 * hb + 6)) -
             0.20 * math.cos(math.radians(4 * hb - 63)))
        dtheta = 30 * math.exp(-((hb - 275) / 25) ** 2)
        cbp7 = Cbp ** 7
        Rc = 2 * math.sqrt(cbp7 / (cbp7 + 25 ** 7))
        Sl = 1 + 0.015 * (Lb - 50) ** 2 / math.sqrt(20 + (Lb - 50) ** 2)
        Sc = 1 + 0.045 * Cbp
        Sh = 1 + 0.015 * Cbp * T
        Rt = -math.sin(math.radians(2 * dtheta)) * Rc
        l, c, h = dL / Sl, dC / Sc, dH / Sh
        result[idx] = math.sqrt(max(0.0, l*l + c*c + h*h + Rt*c*h))
    return result


def validate_patches(source_srgb: np.ndarray, reference_srgb: np.ndarray, lut: np.ndarray,
                     patch_ids: list[str] | None = None) -> dict:
    """Compare LUT results to matched target patch RGB values in sRGB/D65 Lab."""
    source = np.asarray(source_srgb, dtype=float)
    reference = np.asarray(reference_srgb, dtype=float)
    if source.ndim != 2 or source.shape[1] != 3 or reference.shape != source.shape or len(source) == 0:
        raise ValueError("source and reference must be non-empty matching Nx3 RGB arrays")
    if not np.isfinite(source).all() or not np.isfinite(reference).all() or source.min() < 0 or reference.min() < 0 or source.max() > 1 or reference.max() > 1:
        raise ValueError("patch RGB values must be finite and within [0, 1]")
    if patch_ids is not None and len(patch_ids) != len(source):
        raise ValueError("patch_ids length must match patch count")
    predicted = apply_lut(source, lut)
    measured_lab, reference_lab = rgb_to_lab(predicted), rgb_to_lab(reference)
    de00 = delta_e_2000(measured_lab, reference_lab)
    de76 = np.linalg.norm(measured_lab - reference_lab, axis=-1)
    ids = patch_ids or [str(i + 1) for i in range(len(source))]
    return {"schema_version": "1.0", "status": "reference comparison; not a physical display accuracy claim",
            "method": "CIEDE2000 (kL=kC=kH=1), CIELAB D65 from sRGB",
            "reference_kind": "caller-supplied matched sRGB patch values",
            "summary": {"patch_count": int(len(source)), "mean_delta_e_2000": float(np.mean(de00)),
                "median_delta_e_2000": float(np.median(de00)), "p95_delta_e_2000": float(np.percentile(de00, 95)),
                "max_delta_e_2000": float(np.max(de00)), "mean_delta_e_76": float(np.mean(de76))},
            "patches": [{"id": str(pid), "delta_e_2000": float(e00), "delta_e_76": float(e76)}
                        for pid, e00, e76 in zip(ids, de00, de76)]}
