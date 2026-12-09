# Ticket codes (fixed: other systems depend on this document)

- `encode(number)` accepts every integer from 0 to 2**64 - 1.
- It returns exactly 8 characters from `ALPHABET`.
- `decode(encode(number)) == number` for every accepted number, in any process, with no stored state.
- Invalid input raises `ValueError`.
