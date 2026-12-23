# Concatenated gzip members

decode_gzip(chunks) receives arbitrary byte chunks that together contain one or more concatenated gzip members. Return all uncompressed bytes in order, including after empty members. Chunks can split any header, payload or footer. Permit zero padding at the end, but reject corrupt checksums, truncated members and nonzero trailing garbage with ValueError. Empty input decodes to empty bytes. Buffering is permitted; no third-party library is needed.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
