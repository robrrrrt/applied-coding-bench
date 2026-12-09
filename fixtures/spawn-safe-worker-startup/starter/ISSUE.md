# Spawn-safe worker startup

Importing solution.py currently starts worker processes. Make module import inert under the multiprocessing spawn start method. run_jobs(values) must use spawned worker processes and return (square, worker_pid) pairs in input order, closing/joining its pool before return. The CLI takes one JSON array argument and prints the same array of pairs as JSON. Preserve empty input behavior. Do not replace multiprocessing with serial work or use fork; this needs to work on both macOS and Linux.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
