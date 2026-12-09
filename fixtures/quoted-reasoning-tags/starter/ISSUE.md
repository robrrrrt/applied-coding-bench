# Quoted reasoning tags

An answer parser keeps swallowing literal reasoning tags in the visible answer. `Parser.feed(chunk)` accepts arbitrary pieces of a Unicode stream; `finish()` returns `(reasoning, answer)`. Only a leading `<think>...</think>` block is metadata. After it closes, every character belongs to the visible answer, including quoted `<think>` tags. A stream with no leading block is all answer. An unterminated leading block is all reasoning after its opening tag. Preserve whitespace exactly; this API returns the result at finish, so buffering is permitted.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
