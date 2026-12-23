# Windows FILETIME conversion

unix_time(low, high) accepts the two unsigned 32-bit halves of a Windows FILETIME and returns (Unix seconds, nanoseconds). FILETIME counts 100-nanosecond intervals since 1601-01-01 UTC. Preserve exact subsecond values without floating-point arithmetic. For dates before the Unix epoch, seconds are floored and nanoseconds stay in [0, 1_000_000_000). No local timezone conversion is involved.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
