# Multiline CSV records

read_records(text) and write_records(rows) must round-trip CSV with comma delimiters, double-quote escaping and embedded CR/LF within quoted fields. Preserve empty fields and all text exactly, including newline characters inside fields. read_records returns lists of strings; write_records returns text with CRLF between records. Empty input/rows yield []/empty text. No line-by-line splitting before CSV parsing.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
