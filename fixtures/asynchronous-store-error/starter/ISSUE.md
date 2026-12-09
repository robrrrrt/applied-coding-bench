# Asynchronous store error

StoreQueue.submit(work) accepts an awaitable and returns its scheduled task. drain() takes the current queue as one batch, waits for every task in that snapshot, then raises the first failure in submission order if any. Successful later tasks must still finish before an earlier failure reaches the caller. Tasks submitted while a drain is in progress belong to the next drain. A completed failure must not be silently discarded, and a drained batch is not replayed. Use single-event-loop asyncio semantics; cancellation of drain itself is outside this fixture's contract.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
