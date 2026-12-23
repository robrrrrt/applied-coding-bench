Our latency report must use the nearest-rank 95th percentile: sort N samples, then select rank ceil(0.95*N), with ranks starting at 1. For an empty input return count 0, p95 0 and slow false. A sample is slow only when p95 is strictly greater than the threshold. summarize must not change the caller's samples. distribution is also a public helper: its contract sorts its working buffer in place.

Review `accounting.py` against the behaviour described above. Fix every defect you find, keep behaviour that is already correct, and add tests.

Then write `findings.json` in this form, with one entry per defect you found:

    {"findings": [{"symbol": "name of the function whose code was wrong", "summary": "what was wrong"}]}

Report only real violations of the described behaviour. If there is no defect, leave `accounting.py` unchanged and write `{"findings": []}`.
