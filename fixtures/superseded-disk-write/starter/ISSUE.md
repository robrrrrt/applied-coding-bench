# Superseded disk write

DiskStore.submit(key, data, gate) queues a background write and returns its asyncio Task. A later submission for the same key supersedes every earlier write, even if the older write completes last. Use real files under the supplied root and atomic publication; read(key) returns the latest successfully published bytes or None. A task awaits its supplied asyncio.Event gate before doing disk work. Different keys are independent. Keys are simple ASCII alphanumeric strings. Remove temporary files after completion. Submission order, not completion order, defines which value is current.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
