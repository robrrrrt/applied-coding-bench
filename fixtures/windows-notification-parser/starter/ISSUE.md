# Windows notification parser

decode_notifications(buffer) decodes a completed Windows FILE_NOTIFY_INFORMATION buffer into ordered (action, name) tuples. Each record starts with three little-endian DWORDs: NextEntryOffset, Action, FileNameLength. Names are UTF-16LE with a byte count and no terminator. Non-final records can have padding: follow NextEntryOffset, not the apparent string length. Zero offset marks the final record. Empty input yields []. Reject truncated headers/names, odd byte lengths, invalid UTF-16, overlapping/unaligned/out-of-bounds next offsets with ValueError. Ignore trailing padding after the last name. This fixture verifies recorded binary data, not the Windows notification syscall.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
