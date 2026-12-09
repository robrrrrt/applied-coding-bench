# Cancellation polling

After cancel, the Running row stays visible. Status.apply(payload) parses a JSON response with running, current_model, and current_bench_id. Both identifiers must be null when idle. A valid idle response clears the previous identifiers; an invalid response leaves the entire prior state unchanged and returns False. Running responses require both nonempty string identifiers. The running field must be a boolean. apply returns True on a valid update. Extra unrelated fields are allowed.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
