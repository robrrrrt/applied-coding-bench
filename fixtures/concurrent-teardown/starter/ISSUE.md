# Concurrent teardown

Resource.close() is asynchronous and may be called concurrently. It must release the backend exactly once, and every caller must wait for that same release to finish. A cancelled waiter must not cancel the shared release; another waiter still completes. A release failure must propagate consistently to all current and later callers, without silently succeeding or starting a second release. The supplied release callback is an async no-argument callable.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
