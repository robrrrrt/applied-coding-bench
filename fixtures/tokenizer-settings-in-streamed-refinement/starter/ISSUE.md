# Tokenizer settings in streamed refinement

refine(model, text, trust_remote_code, factory, stream=False) loads a tokenizer using factory(model, trust_remote_code=...). Both ordinary and streaming refinement must forward the caller's explicit True or False unchanged. Encode and decode with that tokenizer. Ordinary calls return the normalized text; streaming calls return an iterator whose concatenated strings are the same normalized text. Do not load twice or execute actual remote code: factory is an injected boundary. A tokenizer may map one token to several Unicode characters.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
