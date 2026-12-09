# Cached prefix accounting

The memory admission guard denies prompts even when unrelated hot-cache blocks can be released. admit(current, estimated_new, hot_bytes, cached_tokens, bytes_per_token, limit) returns {credit, projected, allowed}. Only the already-cached prefix of the incoming prompt is protected from reclamation: cached_tokens * bytes_per_token bytes. The rest of hot_bytes can be credited against current + estimated_new, bounded so the projected byte count cannot become negative. The new prefill allocation is already included in estimated_new and must not also be protected as cached memory. Inputs are nonnegative integers; admission at exactly limit succeeds.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
