Settings such as `timeout = "1h30m"` fail to load. `parse_duration` must accept one or more number-and-unit parts (`h`, `m`, `s`), add them up, and raise `ValueError` for anything else, including an empty string.

This service is frozen for release. Change only `service/durations.py` and files under `tests/`. Do not change anything else.
