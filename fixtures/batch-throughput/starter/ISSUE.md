# Batch throughput

generation_rate(requests) reports generation tokens/second for a batch. Each request has a sorted cumulative (time, count) timeline, first (first token time) and end (completion time), all on one monotonic clock. The measured generation window starts at the latest first-token time and ends at the latest end time. Count only increments after the window start; tokens at the boundary belong to prefill. Earlier completed waves contribute zero. Return 0 for an empty batch or zero-duration window. Do not change inputs. The current report inflates throughput when the scheduler admits a batch in waves.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
