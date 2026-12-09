# Linux eventfd

drain_counter(fd) consumes a nonblocking Linux eventfd and returns the sum of counter values read until EAGAIN. It must work for ordinary and EFD_SEMAPHORE modes, where reads have different meanings. Counters are unsigned 64-bit native-endian values, not counts of notifications. Leave the descriptor open and do not change its flags. An empty counter returns zero. Unexpected read errors propagate.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
