# Process snapshot disagrees with native accounting

On macOS the snapshot succeeds but physical memory footprint and physical
disk-read bytes disagree with the process monitor. Repair the Python binding
in `usage.py`. Preserve the version-2 native structure and snapshot interface,
including byte units and page-in counts. Run `python3 -m unittest test_usage`.
