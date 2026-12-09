# SQLite online backup

backup_database(source_path, destination_path) must produce a consistent standalone SQLite snapshot while the source remains open in WAL mode. Include committed data still in the WAL and exclude uncommitted changes. The destination can already exist and must be replaced logically with the source database contents. Do not close or checkpoint a caller-owned source connection, copy live database files, or remove the source WAL. Leave a usable standalone destination after the function returns. This helper opens and owns its own connections.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
