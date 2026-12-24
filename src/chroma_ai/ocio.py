"""Optional OpenColorIO named-color-space adapter.

This adapter executes transforms defined in the selected OCIO config. It does
not infer camera spaces or create a display/view transform.
"""
from dataclasses import dataclass
from pathlib import Path
import numpy as np


@dataclass
class OCIOColorTransform:
    input_space: str
    output_space: str
    config_path: str
    config_cache_id: str
    _processor: object

    @classmethod
    def from_config(cls, config_path: str | Path, input_space: str,
                    output_space: str) -> "OCIOColorTransform":
        try:
            import PyOpenColorIO as ocio
        except ImportError as exc:
            raise RuntimeError("OpenColorIO is optional; install chroma-ai[ocio] to use config transforms") from exc
        config_path = Path(config_path).resolve()
        config = ocio.Config.CreateFromFile(str(config_path))
        if config.getColorSpace(input_space) is None:
            raise ValueError(f"input color space {input_space!r} is not defined in the selected OCIO config")
        if config.getColorSpace(output_space) is None:
            raise ValueError(f"output color space {output_space!r} is not defined in the selected OCIO config")
        processor = config.getProcessor(input_space, output_space).getDefaultCPUProcessor()
        return cls(input_space, output_space, str(config_path), config.getCacheID(), processor)

    def apply(self, rgb: np.ndarray) -> np.ndarray:
        """Return transformed floating RGB; the caller's original is untouched."""
        source = np.asarray(rgb, dtype=np.float32)
        if source.ndim < 1 or source.shape[-1] != 3 or not source.size or not np.isfinite(source).all():
            raise ValueError("expected non-empty finite RGB data")
        result = np.ascontiguousarray(source).copy()
        self._processor.applyRGB(result)
        if not np.isfinite(result).all():
            raise ValueError("OCIO transform returned non-finite values")
        return result

    def metadata(self) -> dict:
        return {"engine": "OpenColorIO", "config_path": self.config_path,
                "config_cache_id": self.config_cache_id, "input_space": self.input_space,
                "output_space": self.output_space, "display_view_transform_applied": False,
                "spaces_were_explicitly_selected": True}
