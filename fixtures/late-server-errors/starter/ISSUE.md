# Late server errors

A JSON request emits whitespace keepalives while waiting for its result. After headers have been sent, a late exception currently truncates the body. `stream_json(work, handlers, interval)` is an async iterator yielding strings: optional whitespace followed by exactly one JSON document. `work` is an awaitable returning a JSON-compatible value. Exception handlers map exception classes to synchronous functions returning JSON-compatible error bodies; find the most specific handler along the exception's MRO. Unknown exceptions propagate. Cancellation propagates and cancels/awaits pending work. Never emit success after an error. This fixture tests the body after committed headers, not a change of HTTP status.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
