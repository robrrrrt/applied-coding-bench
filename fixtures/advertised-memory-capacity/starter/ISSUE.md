# Advertised memory capacity

The memory panel shows a marketed 48 GB machine as 52 GB. memory_label(bytes, whole=False) must express binary GiB capacity using the panel's legacy GB label. Show one fractional digit normally; whole=True rounds halves upward to the nearest integer. Return a string ending in ' GB'. Inputs are nonnegative integers. Keep a separate disk_label function in decimal GB with one fractional digit: changing the memory panel must not change disk units.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
