# oMLX runtime

Two runtime epochs exist (see [Runtime epochs](campaigns.md#runtime-epochs)).
Results from different epochs are not comparable until a bridge says so.

| Epoch | oMLX | Base | Patch series | Status |
|---|---|---|---|---|
| **R2** | 0.8.6rc2+upstream.ac1c1889 (build 4264) | upstream `ac1c1889` (main, 2026-12-14), unpatched | [omlx-patches.patch](../environment/omlx-patches.patch) (version string only) | Current pins in [environment.json](../environment/environment.json). No results yet; bridge from R1 pending. |
| R1 | 0.8.5 (build 4088) | upstream `4586239d` | [omlx-patches-R1.patch](../environment/omlx-patches-R1.patch) | All published local results so far. Pins in this repo's history before R2. |

[Patch series](../environment/omlx-patches.patch) · [Runtime epochs](campaigns.md#runtime-epochs) · [Apache 2.0 notice](../environment/OMLX-LICENSE) · [Pins](../environment/environment.json)

## R2: unpatched upstream

R2 is upstream commit `ac1c18899a034e9c4604b9e6861c4b9aa92897b7` with no code
changes. Its only local commit, `4256db86`, sets the version string to
`0.8.6rc2+upstream.ac1c1889`, so the bench can tell this build from the
`0.8.6rc2` release and record the epoch (see
[Runtime epochs](campaigns.md#runtime-epochs)).

Everything the campaign models need is upstream: Flint oQh v2 loading
([jundot/omlx#6402](https://github.com/jundot/omlx/pull/6402)), Flint expert
offload ([#6404](https://github.com/jundot/omlx/pull/6404)) and oQh v2 expert
offload for other families ([#6427](https://github.com/jundot/omlx/pull/6427)).
R1's constrained Flint tool calls ([#6181](https://github.com/jundot/omlx/pull/6181))
and Flash Next offload ([#6179](https://github.com/jundot/omlx/pull/6179)) are
not in R2. The first was off for every measured model; the second served only
the 172/288-resident Qwen 3.8 Flash Next rows, which stay in R1.

**R2 build.** Built with upstream `make web` and `make app`, reusing the Python
dependency layers of the previous local app (`OMLX_DONOR_APP`; no dependency
manifest changed since that app's base) and compiling all native kernels with
the donor's CPython 3.11 (`PYTHON_BIN`) and `cmake` on `PATH`. Such a build has
no `Resources/Python/__venvstacks__/venvstacks.json`, so that file is absent
from the R2 `binary_sha256` pins. Checks: `codesign --verify --deep --strict`
passed; `tools/omlx_build.py`'s source verification passed; Flint oQh v2,
Qwen 4 oQh v2 (MTP off) and Inkling 2 Mini (NVFP4) each loaded through the
managed backend and answered a coding prompt whose own tests passed.

**R1 → R2 differences outside oMLX's own code.** Bundled Python 3.11.10 →
3.11.18; `huggingface_hub` 2.5.0 → 2.6.0; `fastapi` 0.165.0 → 0.165.2; the
file trees of `mlx`, `tokenizers`, `safetensors`, `tiktoken`, `xgrammar` and
`openai_harmony` changed (see `inference_dependencies`). Treat any R1 → R2
comparison as needing the bridge.

**Memory guard and host settings.** R2 runs oMLX's `balanced` memory guard
(R1 ran `aggressive`). The reference host raises `iogpu.wired_limit_mb` to
44694, which is below the aggressive tier's static ceiling (46.5 GB on the
48 GB reference Mac); oMLX warns that a request past the wired limit can then
crash the GPU. The balanced tier keeps oMLX's own limit lower, and models that
do not fit with room for a full context offload some experts instead (Flint
oQ6e at 75% resident). Record the wired limit in each campaign's notes.

## R1 patches

Unpatched upstream oMLX of R1's time behaves differently in the ways listed
below, so R1 results are not directly comparable with a stock build of that
base for the configurations each patch affects.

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

## Build the pinned source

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

The patched `omlx` subtree must hash to the pinned `backend_tree` (R2: `0e143862ed38577e560a411952d35b1aebce8604`; R1 was `01d4577db0cb39b5378ced7c1ec988dd454b0d0b`).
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
