# Text-only model export

load_weights(config, weights, text_sanitize, vision_sanitize) chooses the sanitizer appropriate to an export. A text-only export has no vision_config or has vision_config=None; it must use text_sanitize. A present dictionary, including an empty dictionary, denotes a vision export and must use vision_sanitize. Pass weights through unchanged to the selected callable and return its result; never invoke both. Do not alter config or weights. Missing optional vision configuration is valid, not an error.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
