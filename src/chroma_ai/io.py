"""Image loading helpers."""
import numpy as np
from PIL import Image


def load_rgb(path: str) -> np.ndarray:
    with Image.open(path) as im:
        # Deliberately don't silently apply or discard an ICC transform.
        if im.info.get("icc_profile"):
            raise ValueError("input contains an ICC profile; v0.1 does not transform profiles. Convert to sRGB explicitly.")
        return np.asarray(im.convert("RGB"), dtype=np.float64) / 255.0
