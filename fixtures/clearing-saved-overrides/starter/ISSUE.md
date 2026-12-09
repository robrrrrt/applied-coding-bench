# Clearing saved overrides

Users cannot clear saved alias/type overrides. `save_patch(path, model, patch)` applies a JSON object to one model's saved settings. Absent fields preserve existing values. Explicit null removes the saved override so `effective(path, model, defaults)` uses that field's default. False, zero and empty strings are valid saved values. Preserve other fields/models. The persisted file has shape `{"models": {id: {field: value}}}`. `effective` returns a fresh merged dictionary without changing the defaults.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
