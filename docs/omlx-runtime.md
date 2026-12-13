# oMLX runtime

The published local results were served by **oMLX 0.8.5 with four local
patches**. Unpatched upstream oMLX behaves differently in the ways listed
below, so results from a stock build are not directly comparable for the
configurations each patch affects.

[Patch series](../environment/omlx-patches.patch) · [Runtime epochs](campaigns.md#runtime-epochs) · [Apache 2.0 notice](../environment/OMLX-LICENSE) · [Pins](../environment/environment.json)

## Patches

The base is upstream commit `4586239d09ada1ecd5466c31b17ec37f6c1cb274`.

| Local commit | Change | Upstream | Configurations affected |
|---|---|---|---|
| `8f201f1b` | Constrained native tool calling for Flint models | [jundot/omlx#6181](https://github.com/jundot/omlx/pull/6181) (open) | None. The code path is off for every measured model. |
| `129193c5` | Pass tokenizer trust through streamed refinement | Fixed upstream by [jundot/omlx#5930](https://github.com/jundot/omlx/pull/5930), which is not in the base | Quantizing checkpoints whose tokenizer runs trusted code (Qwen 4 oQ5h). Serving is unchanged. |
| `5f7540f1` | Correct the Qwen 4 text-only weight sanitizer | [jundot/omlx#6178](https://github.com/jundot/omlx/pull/6178) (merged after 0.8.6rc1) | Loading Qwen 4 35B-A3B oQ5h |
| `fd43d9d1` | Expert offload for floating-point and oQh Flash Next checkpoints | [jundot/omlx#6179](https://github.com/jundot/omlx/pull/6179) (open) | The two 172/288-resident Qwen 3.8 Flash Next configurations. Fully resident runs do not use offload. |

None of the patches changes sampling (temperature, top-p, top-k) or how
reasoning effort is mapped. The bench's thinking-budget observer is separate
instrumentation (see below).

## Build the patched source

`tools/omlx_build.py` clones upstream at the pinned base, applies the patch
series and checks the result against the pins in
[environment.json](../environment/environment.json):

```sh
python3.12 tools/omlx_build.py source --source ../omlx-source
python3.12 tools/omlx_build.py build-app --source ../omlx-source
```

- `source` only prepares and verifies the tree. F001 uses this checkout as its
  fixture input, so you need it even when inference runs elsewhere.
- `build-app` also runs the upstream `make web` and `make app` targets. Install
  the resulting app, or point a managed-backend configuration at its
  `Contents/MacOS/omlx-cli`.

The patched `omlx` subtree must hash to `01d4577db0cb39b5378ced7c1ec988dd454b0d0b`.
The build refuses a changed patch file or a different tree.

## Thinking budget

A hard thinking budget is only trusted when the server shows that it
enforces it. The managed backend starts oMLX with a small observer that logs
when a thinking budget is created, closed or forced. A run checks those
events. A server without the observer can still be measured through an
endpoint profile that lists the budget under `unverified_controls`.

## Checkpoints

[checkpoints.json](../environment/checkpoints.json) pins every file of each
measured checkpoint by SHA-256.

- Qwen 3.8 Flash Next REAP-288 oQ2h is published as
  [robrrrrt/Qwen3.8-Flash-Next-REAP-288-oQ2h](https://huggingface.co/robrrrrt/Qwen3.8-Flash-Next-REAP-288-oQ2h);
  its files are byte-identical to the measured ones.
- The MLX 4-bit build and GPT-OSS 20B are pinned to Hugging Face revisions.
- The Qwen 4 and Qwen 3.6 oQ5h quantizations were made locally and are not
  published yet. Their hashes are listed so a later upload can be checked.
