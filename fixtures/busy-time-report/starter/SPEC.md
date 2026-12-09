# Busy time

`merge(intervals)` takes a list of `(start, end)` integer pairs and returns the merged, sorted list of tuples.

- Input may be in any order and must not be modified.
- Intervals that overlap or touch (`end` equals the next `start`) are merged.
- An interval contained in another disappears into it.
- Empty intervals (`start == end`) are dropped.
- `end < start` raises `ValueError`.
