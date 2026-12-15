# Run a campaign

A campaign runs several models through the same fixtures so their results can be compared and published together. This page covers planning one, pinning what affects the scores, and keeping results comparable when the inference runtime changes later.

## What a score depends on

A sample's outcome depends on more than the checkpoint:

| Part | Examples | How it can move a score |
|---|---|---|
| Checkpoint | weight files, tokenizer, chat template | different answers |
| Inference runtime | oMLX version and patches, MLX, mlx-lm, mlx-vlm, transformers, kernels, parsers | different answers for the same weights |
| Runtime speed | kernels, scheduling, memory behavior, expert offload | a coding sample has a wall-clock deadline (30 minutes by default) and a timeout counts as a failure, so a faster runtime can turn timeouts into passes with every token unchanged |
| Agent and guests | Claude Code version, guest images and toolchains | a different agent loop or build environment |
| Controls | context, output and thinking budgets, sampling, deadline, internet | see [Controls](methodology.md#controls) |
| Host | Mac model, memory, wired GPU limit | speed, and whether a model fits without offload |

Each record already identifies most of these: `deployment_sha256` (the model's deployment receipt), `environment_sha256` (the environment lock), `controller_lock_sha256`, `profile`, `epoch` and `prompt_cache_cleared`. [environment.json](../environment/environment.json) pins the reference runtime, its oMLX source and patches, the inference packages, the guests and the host.

## Runtime epochs

Call one exact serving stack a **runtime epoch**:

- the oMLX source commit and patch series;
- the inference package versions and built binary hashes;
- the Claude Code version and the guest images.

Give each epoch a short name (R1, R2 and so on) and record it in [oMLX runtime](omlx-runtime.md), with a patch table that says which configurations each patch affects. Set the same name as `reference_runtime.omlx.epoch` in [environment.json](../environment/environment.json). Add the epoch's pin summary to [runtime-epochs.json](../environment/runtime-epochs.json) and make it `current`; the results site shows that summary for the selected runtime, and a test checks the current entry against environment.json. For the epoch it replaces, set `pins_commit` to the last commit with its pins.

The bench records the epoch on every oMLX sample. When the app's version and build match the pinned ones it writes the pinned name; otherwise it writes `unpinned:<version> (build <n>)` and says so at the start of the run. Records from before epochs were recorded count as R1. Endpoint models record no epoch.

Rules:

1. **Pin before the first scored sample.**
   - Build the runtime from source with `tools/omlx_build.py`, so it can be rebuilt exactly later.
   - Don't update oMLX, MLX, Claude Code or the guests while the campaign runs.
   - An app that updates itself, or that you also use for daily work, is not a pin.
2. **One epoch per run folder.** The results tables show one row per model and epoch (and per profile, when it is not `standard`), and the site's leaderboard shows one epoch at a time. Still keep each epoch's results in their own run folder, so each folder describes one serving stack.
3. **Compare within an epoch.** Results from different epochs are not comparable until a bridge (below) shows that they are.
4. **Never overwrite older results.** They stay published with their epoch. A model re-run in a new epoch gets a new row.
5. **A forced change starts a new epoch.** If a bug forces a runtime change mid-campaign, finish or stop the current epoch, define the next one and bridge.

## Bridge between epochs

Do this whenever the runtime changes and you want older rows to stay comparable.

1. **Numerics check, per model (minutes each).**
   - Run about 20 fixed prompts with greedy decoding (temperature 0, concurrency 1) on the old and new runtimes.
   - Compare the generated tokens and the top log-probabilities along the shared prefix.
   - Identical tokens mean the new runtime gives that model the same answers. Its quality results carry forward; its timings do not.
2. **Anchor re-runs (when the numerics check differs, or speed changed materially).**
   - Keep a few anchor models that span formats and architectures, all with results in the old epoch.
   - Re-run them on the core fixture set (below) in the new epoch, at the old pass count or more.
   - Compare pass rates with their ranges, timeouts, cap hits and tokens per sample.
3. **Same-checkpoint A/B (once per bridge).**
   - Run one anchor on a rebuilt copy of the old runtime and on the new runtime, close together in time, on the same host.
   - This separates the runtime's effect, including speed, from everything else.
4. **Decide and record the outcome**, next to the epoch definition:

   | Evidence | Older rows are |
   |---|---|
   | Numerics identical | carried forward for quality; timings marked as from the old epoch |
   | Anchors within their ranges | comparable, with a note naming the anchors |
   | Anchors outside their ranges | kept in their own epoch; re-run the models you still report |

**Checkpoints change too.** If a checkpoint file is rewritten, even a tensor the measured configuration never loads, its hashes no longer match the lock. Restore the measured files for a bridge, or record the change and run the numerics check.

**Speed changes.** Timeouts are already reported as their own outcome. Configurations that offload experts to SSD run several times slower; run them under a named deadline profile with the watchdog enforcing (see [Profiles](configuration.md#profiles)) rather than let the standard deadline turn slow work into timeouts. When comparing across epochs, also compare the pass rate over finished samples, since that part does not depend on speed. Keep the deadline unchanged, so rows stay comparable with earlier epochs.

**When to start a new epoch.** Not for every release. Start one when a release changes kernels, parsers, loaders or sampling for models you report, when you need a fix, or on a fixed cadence. The numerics check makes it cheap to carry forward every model whose answers did not change.

## Plan a campaign

1. **List the models and baselines.** Compare each build with the others in its family at similar sizes, and with a higher-precision build or the vendor's release where one fits in memory. A score alone says little.
2. **Choose a core fixture set.**
   - Prefer fixtures that already have results in the current epoch for the rows you will compare against.
   - Fixtures every model passes still catch badly broken builds, but they don't rank models. Keep them only when you need totals comparable with earlier rows.
   - Add other groups after the core set. They can also serve as held-out fixtures for decisions made on the core set.
3. **Fix controls and sampling in advance.**
   - Within a family, compare builds at identical settings.
   - If you test several sampling settings, fix the rule for choosing one before running, choose one setting per family rather than per build, and report the chosen setting's score on fixtures the choice was not made on.
4. **Choose passes.**
   - One pass of N pass/fail fixtures gives a 95% range of roughly ±1/√N, about ±12 points at 68 fixtures and ±25 at 15.
   - Differences between quantizations of one model are often smaller than that, so plan several passes on the fixtures you compare.
   - Raising `--passes` later adds only the missing samples.
5. **Budget machine time.** Sum the expected sample times from the [fixture catalog](../FIXTURES.md) for each model and pass. Add setup and grading. Run a short pilot to measure real times before committing.
6. **Check capacity and storage.**
   - Each model must fit at the configured context, with the guests running, before it is scored; otherwise record its expert residency.
   - Plan disk for the checkpoints, the guest bases and the peak runtime cache (see [Storage](environment.md#storage)).

## Run

- Use one results folder per model configuration and epoch. Repeating a command resumes it.
- Pass `--clear-prompt-cache` when timings matter.
- Keep failed and infrastructure outcomes. Never retry a wrong answer to get a pass.
- Between runs, `tools/storage.py` lists caches and failed guests that can be removed.

## Publish

Follow [Publish results](publishing.md). For a campaign, also publish:

- the epoch definition and its patch table;
- the bridge outcome for any older rows shown beside the new ones;
- the sampling rule and the fixtures it was decided on, if settings were chosen by testing.
