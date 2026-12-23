# SQLite parent update

save_parent(connection, id, name) creates a parent or updates its name while preserving its identity and child rows. The schema uses parent(id INTEGER PRIMARY KEY, name TEXT) and child(id INTEGER PRIMARY KEY, parent_id REFERENCES parent(id) ON DELETE CASCADE, value TEXT), with foreign keys enabled. The caller owns the transaction: do not commit or roll back inside this helper. Return None. Existing code loses child records when the parent name changes.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
