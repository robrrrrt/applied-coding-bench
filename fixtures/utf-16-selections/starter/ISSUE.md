# UTF-16 selections

selected_text(text, location, length) receives an NSRange-style selection measured in UTF-16 code units. Return the selected Unicode text without normalization. Supplementary characters occupy two units; combining marks are separate characters. Reject negative/out-of-bounds ranges and ranges that split a surrogate pair with ValueError. An empty range at the end is valid. The current implementation shifts selections after emoji.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
