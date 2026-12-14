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

- **Server:** the `server_profile` in [environment.json](../environment/environment.json) (prefill priority `context`, chunked prefill, concurrent priority `decode`, decode fairness, balanced memory guard with prefill guard, cache on, repetition penalty 1.0), with maximum concurrent requests equal to `--max-concurrent-requests`.
- **Model:** context window, maximum output tokens, temperature, top-p and top-k from the fixture's policy; thinking on, with the budget set to `thinking_tokens` or disabled when the fixture has none; expert offload on only when `resident_fraction` is below 1, at that fraction; the PLE table on SSD for models that have one (see [PLE table](#ple-table)); remote code trusted only for checkpoints listed in [checkpoints.json](../environment/checkpoints.json).
- **Constrained tool calls:** off unless the model definition sets `constrained_tool_calls: true` (see [Constrained tool calls](#constrained-tool-calls)).
- **Everything else that changes answers or timing is off or unset,** including forced sampling, MTP, speculative decoding, draft models, KV compression, guided decoding, adapters, and extra chat-template or sampling overrides.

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

## Constrained tool calls

`constrained_tool_calls` in a model definition (default `false`, oMLX backends only) makes oMLX constrain the model's tool calls to the declared tool schemas. Set it only for a model whose native tool-call format does not produce valid calls without it; RecursiveSI Flint is the intended case. It needs [jundot/omlx#6181](https://github.com/jundot/omlx/pull/6181), which runtime R1 carried and R2 (unpatched upstream) does not, so leave it off on R2.

The value is checked like every other setting, applied on model load, recorded in each sample's deployment receipt, and shown on the leaderboard next to the model. It is a serving aid: other models get no such help, so a malformed call counts against them. Changing it needs a fresh results directory. Response fixtures send no tools, so it affects only coding fixtures.

## PLE table

Some Qwen models add per-layer embeddings (PLE): a large hashed n-gram embedding table that feeds extra token context into the model. oMLX calls the setting `qwen4_ple_ssd_offload`; the bench calls the fixture parameter `ple_placement`. They are the same table.

| | |
|---|---|
| Fixture parameter | `ple_placement`, default and only value `ssd_when_applicable` |
| oMLX setting | `qwen4_ple_ssd_offload`, set to `true` for every model whose oMLX listing reports it as supported; absent otherwise |
| Effect | The table stays on disk and its rows are read through memory mapping as tokens need them, instead of being loaded into memory. Rows in the OS page cache are read from memory. This frees memory for the rest of the model and the prompt cache; its effect on speed has not been measured. |
| Applied | On model load. The bench unloads the model before it changes the setting. |
| Runtime override | oMLX switches the table to SSD on its own when loading it into memory would exceed the model-memory ceiling. |
| Check | A managed server must log `PLE mode for …: mmap`, or the run stops. |

PLE in the measured checkpoints:

| Checkpoint | PLE | Table |
|---|---|---|
| Qwen 4 35B-A3B oQ5h (`qwen4_moe`) | Yes | 3-gram, base vocabulary 10M, 2048-wide, 8 heads per n-gram, 128 parts; 15.4 GB on disk |
| Qwen 3.8 Flash Next REAP-288 oQ2h and MLX 4-bit (`qwen4_exp`) | Yes | 3-gram, base vocabulary 20M, 2560-wide, 8 heads per n-gram, 128 parts; 32.0 GB on disk (oQ2h) |
| Qwen 3.6 35B-A3B, Qwen3-Coder 30B-A3B, GPT-OSS 20B | No | — |

## Concurrent requests

`--max-concurrent-requests N` (default 4) sets oMLX's maximum concurrent requests for the loaded model, and the bench never has more than that in flight. The slots are shared: one coding guest whose agent sends several requests at once (for example from subagents) can use several, and response fixtures use the rest. Fixtures run together only when their context, output and thinking budgets, reasoning mode and sampling are identical; other groups run one after another.

`--max-guests` (default 1) separately limits virtual machines. Each takes 4 GiB of memory beside the model, so raise it only with memory to spare; macOS allows two macOS guests. No more guests run than there are request slots. With an `endpoint` backend the server's own limits are not checked.

Requests share the model's throughput, so each one is slower than when run alone. A coding fixture's deadline does not change. If a fixture times out, find out why before raising its deadline and running it again. Use `--max-concurrent-requests 1` to compare timings with results measured that way. A results directory keeps the limit it started with.

**Timing runs.** The times the bench records are rough guides, so by default the oMLX prompt cache is left alone and its state at the start of a sample is unknown. When you want comparable timings, `--clear-prompt-cache` empties the SSD and in-memory caches through oMLX's admin API before each sample. That removes every model's entries, not just the one under test, and the app rebuilds them as it is used. It needs `--max-concurrent-requests 1` and `--max-guests 1`, and works only with the `installed` and `omlx` backends.

## Profiles

The `standard` profile uses the catalog defaults. To change controls, give the profile another name, list changed settings in `overrides`, and list settings the server cannot enforce in `unverified_controls`. Endpoint models reference a qualification receipt that states the enforced controls and the evidence for them; HTTP acceptance alone does not show that a server enforces a hard thinking limit. With the `installed` and `omlx` backends a named profile may change only sampling (`temperature`, `top_p`, `top_k`), which the bench writes into the server settings and checks before each batch, and deadlines (`author_seconds`, `transport_timeout_seconds`), which the bench enforces itself. Use an endpoint for other changed controls.

**Slow configurations.** Experts offloaded to SSD can make a model several times slower, so the standard 30-minute coding deadline would turn work into timeouts. Give such configurations a named profile with a longer deadline and the watchdog in `enforce` mode:

```json
"profile": {"name": "offload-deadline", "overrides": {"author_seconds": 14400, "transport_timeout_seconds": 14400},
            "watchdog": "enforce", "stall_seconds": 1800}
```

The watchdog (`tools/watchdog.py`) reads every streamed reply in the gateway. It fires when the output ends in a long, short-period repetition (16,000 characters repeating with a period of at most 2,000), when the same reply arrives four times, when three replies in a row are empty, or, in `enforce` mode, when a stream sends nothing for `stall_seconds`. In `enforce` mode it then stops the agent and records the sample as `loop` or `stall`: not graded, like `timeout`. In the default `observe` mode, used by the standard profile, it only records what fired in the private attempt record, so standard results stay comparable with runs made before the watchdog existed. Rows from a deadline profile are labeled with it; compare them with standard rows on the pass rate over finished samples.

**Large configurations.** oMLX's memory guard refuses a prompt whose prefill would not fit under its ceiling. On the `balanced` tier that ceiling also tracks the memory other processes hold, the coding guest included, so a model that nearly fills the machine can have long prompts refused even though it runs. Such samples end as infrastructure errors, not graded results. On the installed backend a named profile may select another guard tier, or pin a ceiling with the `custom` tier:

```json
"profile": {"name": "guard-38", "memory_guard": {"tier": "custom", "ceiling_gb": 38}}
```

`--configure revert` applies it with the other settings and restores the previous tier and ceiling afterward. The guard only admits or refuses work; it does not change what the model generates. A pinned ceiling no longer shrinks when other processes grow, so choose one that leaves room for the guest and the host. Prefer this to offloading experts, which slows the model.

Each sample records its profile and, for the oMLX backends, its runtime epoch. Samples that differ in either are separate rows in the results and are never treated as duplicates, so `--skip-published` adds only passes that the same model, epoch and profile do not have yet.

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
