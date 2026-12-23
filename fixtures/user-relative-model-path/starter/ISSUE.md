# User-relative model path

A configured draft model `~/models/draft` is mistakenly handed to the remote-repository loader. `configured_path(value, home)` must expand only `~` and `~/...` against the supplied absolute home, leaving ordinary remote IDs (such as `org/model`), absolute paths and None unchanged. `find_draft(candidates, home)` searches local candidate directories for a `config.json` containing `{"draft": true}`, returning the first matching expanded path as a string, or None. Both paths must honor the same home expansion. Invalid/missing config files are skipped. Do not consult the process user's real home.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
