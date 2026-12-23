# Token accounting

Usage sometimes reports more reasoning tokens than generated completion tokens. `usage(tokenizer, reasoning, prompt_tokens, completion_tokens)` should return prompt, completion, total and reasoning token counts. Completion tokens already include reasoning. Count reasoning by encoding stripped nonempty text with `add_special_tokens=False`, then bound that estimate to the nonnegative completion count. Empty/whitespace reasoning is zero without invoking the tokenizer. Preserve supplied prompt/completion counts, assumed nonnegative integers.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
