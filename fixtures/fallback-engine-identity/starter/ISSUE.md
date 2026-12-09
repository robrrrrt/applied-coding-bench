# Fallback engine identity

`complete(requested, aliases, engines, fallback, prompt)` routes to the requested engine, resolved through one alias lookup. An engine exposes `generate(prompt)` and may raise Unavailable. Only that error activates fallback. The public `model` remains the requested name. On fallback to a different actual engine, include `serving_model_id` in the body and `x-serving-model` in headers; ordinary alias resolution must not add these. `accounting.engine` always records the actual engine. Return `{body, headers, accounting}`; preserve all generated text and token counts. Fallback errors propagate.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
