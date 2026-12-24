"""Print a reproducible controlled example of the end-to-end intelligence CLI."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

from chroma_ai.lut import GradeSettings, grade_rgb


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="chroma-intelligence-") as temporary:
        root = Path(temporary)
        # Controlled software fixture only; these values are not physical footage.
        np.save(root / "scene.npy", np.full((8, 8, 3), 0.09, dtype=np.float32))
        mask = np.ones((8, 8), dtype=bool)
        np.save(root / "neutral.npy", mask)
        np.save(root / "gray-anchor.npy", mask)

        source = np.array([[0.0, 0.0, 0.0], [0.25, 0.25, 0.25],
                           [0.5, 0.5, 0.5], [0.75, 0.75, 0.75]])
        reference, _ = grade_rgb(source, GradeSettings(exposure_stops=1.0))
        with (root / "matched-patches.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(["id", "input_r", "input_g", "input_b",
                             "reference_r", "reference_g", "reference_b"])
            for index, (before, after) in enumerate(zip(source, reference)):
                writer.writerow([f"gray-{index}", *before, *after])

        command = [sys.executable, "-m", "chroma_ai", "auto-grade", str(root / "scene.npy"),
                   "--working-space", "linear-srgb-d65", "--neutral-mask", str(root / "neutral.npy"),
                   "--exposure-anchor-mask", str(root / "gray-anchor.npy"),
                   "--validation-csv", str(root / "matched-patches.csv"),
                   "--lut", str(root / "grade.cube"), "--report", str(root / "report.json"),
                   "--size", "17"]
        completed = subprocess.run(command, check=True, capture_output=True, text=True)
        report = json.loads((root / "report.json").read_text(encoding="utf-8"))
        exposure = report["decisions"]["exposure"]
        white_balance = report["decisions"]["white_balance"]
        validation = report["validation"]["summary"]
        print("Controlled software fixture (not physical footage or a measured chart).")
        print(f"Exposure: {exposure['stops']:.6f} EV; confidence score {exposure['confidence']:.6f} (not probability).")
        print("White-balance linear RGB gains: " + json.dumps(white_balance["linear_rgb_gains"], sort_keys=True))
        print(f"LUT: size {report['lut']['size']}; {root / 'grade.cube'}")
        print(f"Matched validation: {validation['patch_count']} patches; mean Delta E 2000 {validation['mean_delta_e_2000']:.9f}; "
              f"p95 Delta E 2000 {validation['p95_delta_e_2000']:.9f}.")
        print("CLI JSON report:")
        print(completed.stdout)


if __name__ == "__main__":
    main()
