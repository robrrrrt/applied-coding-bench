# Git machine-readable status

parse_status(data) accepts bytes from git status --porcelain=v1 -z. Return dictionaries {status, path, original}; original is None except for rename/copy records. Preserve the two status characters. In -z rename/copy records, the destination path is in the first NUL-terminated field and the original path is the next field. Filenames may contain spaces, newlines and the text " -> "; those are literal bytes, not delimiters. Decode filenames as UTF-8 with surrogateescape. Empty input yields []. Reject incomplete fields with ValueError.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
