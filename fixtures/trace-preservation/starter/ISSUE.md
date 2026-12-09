# Trace preservation

`merge(old, new)` combines queued output records from one request. It concatenates `delta_text` and `delta_ids`, and otherwise preserves every field from the newer record, including cumulative text/tokens, finish data, cache counters, first-token time and benchmark trace metadata. It must not alter either input. The final trace currently resets when two outputs are merged. Keep the dataclass public fields and constructor. Future metadata fields added to the record should survive a merge automatically.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
