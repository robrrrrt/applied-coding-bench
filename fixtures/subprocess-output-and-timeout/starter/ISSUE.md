# Subprocess output and timeout

capture(command, timeout) runs one child with stdout and stderr piped. Return {stdout: bytes, stderr: bytes, returncode: int, timed_out: bool}. Drain both pipes concurrently so output larger than either pipe buffer cannot deadlock. On timeout kill and reap the child, retaining all bytes already written on both streams exactly once. The child does not spawn descendants. Do not leave it running or a zombie. Preserve nonzero exit status when a child completes normally.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
