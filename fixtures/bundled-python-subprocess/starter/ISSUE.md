# Bundled Python subprocess

run_child(interpreter, script, environment) starts the supplied absolute Python interpreter and returns stdout as text, raising on failure. The host app's environment can contain PYTHONHOME and PYTHONPATH for a different bundled interpreter. The child must use its own standard library and normal import path, with those two inherited overrides removed. Preserve every unrelated environment entry and do not mutate the supplied mapping. The script path may contain spaces. Bound subprocess completion with a 10-second timeout.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
