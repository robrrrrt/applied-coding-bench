# Shared disk budget

Cache(root, limit) stores immutable byte blocks for multiple models under one shared byte limit. put(model, key, data) replaces that key and evicts the globally least recently used blocks until total bytes fit. get(model,key) returns bytes or None and refreshes recency on a hit. A block larger than the entire limit is rejected by returning False without changing prior entries; accepted writes return True. Each model/key is a distinct identity. Replacing a key counts only its new bytes. No temporary/evicted files may remain counted or on disk. Keys and model names are simple alphanumeric strings.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
