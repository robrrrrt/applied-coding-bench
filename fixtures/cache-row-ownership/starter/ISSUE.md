# Cache row ownership

extract_row(batch, index) returns an independently owned cache row. A row is a nested JSON-like dictionary of mutable lists/dictionaries and immutable scalar metadata, including keys, values, positions and offset. Mutating any nested object in the extracted row must not change the batch or another extraction. Preserve all values and reject out-of-range indices with IndexError. This fixture tests ownership semantics using ordinary containers; it does not measure native MLX/Metal cache kernels.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
