# Valid video upload rejected at the size limit

The upload path rejects some valid video data URIs when the decoded payload
is exactly at the configured byte limit. Fix the upload path so it accepts
nonempty valid payloads up to that limit and rejects larger ones. Preserve
strict validation, the file contents, suffix and digest, and the early rejection
of obviously oversized requests.

Run the visible smoke test with `python3 -m unittest discover -s tests`.
