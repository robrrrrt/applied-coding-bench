# Case-sensitive file index

index_files(directory) returns a mapping from relative POSIX path to byte contents for regular files in a tree. Preserve filesystem path identity: on a case-sensitive volume, Readme and README are different files, including in nested directories. Do not lowercase or casefold paths. Exclude symlinks. The grader creates and verifies a case-sensitive APFS volume in the disposable macOS guest; it does not assume the default volume is case-sensitive.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
