# Locale-aware percentages

`percent_value(label)` parses a localized percentage label into percentage points (42% means 42, not .42). Labels may have ordinary, nonbreaking (U+00A0) or narrow nonbreaking (U+202F) spaces around the value, as digit grouping, or before `%`. A dot or comma is the decimal separator. Preserve signs and decimal precision. Reject missing `%`, mixed/multiple decimal separators, nonnumeric text and nonfinite values with ValueError. The result is a float. Reported labels now fail after a locale change.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
