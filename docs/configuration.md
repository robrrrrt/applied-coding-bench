# Model configuration

A configuration file is JSON with `schema: 1`, a named `profile`, an `environment` and a `models` list. Relative paths resolve against the configuration file. Examples contain no credentials; credentials come from environment variables named by `api_key_env`.

## Models

Every model has a stable `id`, a readable `label`, a `deployment` (`local` or `cloud`) and a `backend`.

| Backend | Use it for | Fields |
|---|---|---|
| `installed` | The oMLX app's own server. Use this whenever oMLX is installed. See [installed example](../examples/installed.json). | `url`, `model`, `api_key_env`, `auth`, `app` (default `/Applications/oMLX.app`), `base_path` (default `~/.omlx`), `resident_fraction` |
| `omlx` | A separate oMLX process the bench starts and stops, for machines without the oMLX app. See [managed example](../examples/omlx.json). | `checkpoint`, `executable`, `resident_fraction`, `separate_process` |
| `endpoint` | Any Anthropic Messages API endpoint, local or cloud. See [endpoint example](../examples/endpoint.json). | `url`, `model`, `api_key_env`, `auth` (`bearer` or `x-api-key`), `qualification` |

Remote endpoints must use HTTPS and must not embed credentials in the URL.

## Required oMLX configuration

The `installed` and `omlx` backends must match one definition before a fixture runs:

- **Server:** the `server_profile` in [environment.json](../environment/environment.json) (prefill priority `context`, chunked prefill, concurrent priority `decode`, decode fairness, aggressive memory guard with prefill guard, cache on, repetition penalty 1.0), with maximum concurrent requests equal to `--max-concurrent-requests`.
- **Model:** context window, maximum output tokens, temperature, top-p and top-k from the fixture's policy; thinking on, with the budget set to `thinking_tokens` or disabled when the fixture has none; expert offload on only when `resident_fraction` is below 1, at that fraction; Qwen4 n-gram tables on SSD where supported; remote code trusted only for checkpoints listed in [checkpoints.json](../environment/checkpoints.json).
- **Everything else that changes answers or timing is off or unset,** including forced sampling, MTP, speculative decoding, draft models, KV compression, guided or constrained decoding, adapters, and extra chat-template or sampling overrides.

A `resident_fraction` or fixture override only changes the corresponding values above.

### Installed oMLX

By default the bench changes nothing. It compares the running server with every configuration the selected fixtures need and rejects the run, listing each difference. Fixtures with different limits (for example F001's output and thinking budget) need different settings, so a mixed selection can only run with `--configure`.

| Flag | Effect |
|---|---|
| none | Check only; reject on any difference |
| `--configure revert` | Apply each required configuration, then restore the previous values when the run ends, fails or is interrupted |
| `--configure keep` | Apply each required configuration and leave the last one in place |

Settings are read and written through oMLX's admin API with the server's API key, and take effect without restarting the server. The bench unloads the model before changing settings. Replaced values are saved to `previous-settings-*.json` in the results directory before any change; use them if a run was killed and could not restore.

The run needs the server to itself. Before each batch the bench checks `/api/status` and refuses to start while other requests are active or waiting, and records the server's activity around each sample. Pause other clients, such as background coding agents. The app bundle is fingerprinted into the run record. Start the server from the oMLX app before a run; you can follow the run on its admin dashboard.

The bench cannot observe the thinking budget inside a running app, so it counts the returned thinking text and marks a hit as inferred. See [methodology](methodology.md#controls).

### Managed oMLX

If the oMLX app is installed, `validate` refuses this backend and points you to `installed`: reusing the app's server keeps the run visible on its dashboard and avoids a second set of caches. Set `"separate_process": true` only if you need a separate server anyway.

The bench reserves the service port, refuses to start if it is in use, and never stops another server. It runs oMLX with a private settings directory, so the app's own settings are untouched, and checks the started server against the definition above. `--configure` has no effect here. See [oMLX runtime](omlx-runtime.md) for the patched build.

## Concurrent requests

`--max-concurrent-requests N` (default 4) sets oMLX's maximum concurrent requests for the loaded model, and the bench never has more than that in flight. The slots are shared: one coding guest whose agent sends several requests at once (for example from subagents) can use several, and response fixtures use the rest. Fixtures run together only when their context, output and thinking budgets, reasoning mode and sampling are identical; other groups run one after another.

`--max-guests` (default 1) separately limits virtual machines. Each takes 4 GiB of memory beside the model, so raise it only with memory to spare; macOS allows two macOS guests. No more guests run than there are request slots. With an `endpoint` backend the server's own limits are not checked.

Requests share the model's throughput, so each one is slower than when run alone. A coding fixture's deadline does not change. If a fixture times out, find out why before raising its deadline and running it again. Use `--max-concurrent-requests 1` to compare timings with results measured that way. A results directory keeps the limit it started with.

**Timing runs.** The times the bench records are rough guides, so by default the oMLX prompt cache is left alone and its state at the start of a sample is unknown. When you want comparable timings, `--clear-prompt-cache` empties the SSD and in-memory caches through oMLX's admin API before each sample. That removes every model's entries, not just the one under test, and the app rebuilds them as it is used. It needs `--max-concurrent-requests 1` and `--max-guests 1`, and works only with the `installed` and `omlx` backends.

## Profiles

The `standard` profile uses the catalog defaults. To change controls, give the profile another name, list changed settings in `overrides`, and list settings the server cannot enforce in `unverified_controls`. Endpoint models reference a qualification receipt that states the enforced controls and the evidence for them; HTTP acceptance alone does not show that a server enforces a hard thinking limit. The `installed` and `omlx` backends support only the standard controls.

Fixture overrides apply after profile defaults. Offline fixtures cannot be made online. The bench configures no model substitutions or provider fallbacks.

## Environment

| Field | Meaning |
|---|---|
| `tart` | Tart executable |
| `linux_base`, `darwin_base` | Prepared guest names, normally `acb-linux` and `acb-darwin` |
| `qualification` | Directory holding each fixture's qualification `summary.json` |
| `lock` | Environment lock written by `tools/environment_lock.py` |
| `omlx_source` | Patched oMLX checkout from `tools/omlx_build.py source`; needed by F001 |

Fixtures that need extra build tools (F419, F420) get them installed in each disposable guest; see [Environment setup](environment.md#provision-guests).
