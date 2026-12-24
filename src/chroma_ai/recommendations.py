"""Explainable, bounded suggestions derived from report measurements."""
import math


def recommend(report: dict) -> list[dict]:
    y = float(report["measurements"]["luminance"]["median"])
    target = 0.18
    if y <= 0:
        stops = 0.0
        reason = "Median relative luminance is zero; exposure cannot be inferred from this measurement."
    else:
        raw = math.log2(target / y)
        stops = max(-2.0, min(2.0, raw))
        reason = (f"Median relative Y is {y:.6f}; a {stops:+.2f} stop suggestion moves it toward "
                  f"the heuristic target Y={target:.2f}. This is not a universal exposure standard.")
    return [{"kind": "exposure", "status": "recommendation", "suggested_stops": round(stops, 4),
             "measured_median_relative_y": y, "heuristic_target_relative_y": target,
             "bounds_stops": [-2.0, 2.0], "explanation": reason,
             "source_modified": False}]
