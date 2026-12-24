# Contributing

1. Create an issue describing the measurement problem and intended use.
2. Keep measured values, estimates, and recommendations distinct in the API and report.
3. Document units, transfer functions, thresholds, assumptions, and failure cases.
4. Add deterministic tests for neutral, clipped, and known-color synthetic inputs.
5. Run `pytest` and `python -m compileall src tests` before opening a pull request.

Do not add copyrighted footage without a license that permits redistribution. Avoid opaque recommendations: users need the underlying metric and calculation. See the MIT license for contribution terms; contributions are submitted under that license.
