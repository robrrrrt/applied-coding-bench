# Run a campaign

A campaign runs several models through the same fixtures so their results can be compared and published together. This page covers planning one and what the bench records about each sample. How you keep a serving stack fixed, name test rounds or compare across server versions is your campaign's own process; the bench does not pin or judge the runtime.

## What a score depends on

A sample's outcome depends on more than the checkpoint:

| Part | Examples | How it can move a score |
|---|---|---|
| Checkpoint | weight files, tokenizer, chat template | different answers |
| Inference runtime | server version, inference packages, kernels, parsers | different answers for the same weights |
| Runtime speed | kernels, scheduling, memory behavior, expert offload | a coding sample has a wall-clock deadline (30 minutes by default) and a timeout counts as a failure, so a faster runtime can turn timeouts into passes with every token unchanged |
| Agent and guests | Claude Code version, guest images and toolchains | a different agent loop or build environment |
| Controls | context, output and thinking budgets, sampling, deadline, internet | see [Controls](methodology.md#controls) |
| Host | Mac model, memory, wired GPU limit | speed, and whether a model fits without offload |

## What each sample records

- `deployment_sha256` names the sample's deployment receipt, kept under `deployments` in the results folder's `matrix.json`. For the installed oMLX backend the receipt holds the app's version, build and file hash, the server profile and the model settings the bench applied. For an endpoint it holds the model, revision and qualification.
- `environment_sha256` (the environment lock for the guests), `controller_lock_sha256` (the bench's own sources), `profile` and `prompt_cache_cleared`.
- `series`, when you pass `--series`: a free label of your choosing, such as a test round or a server version. Results show one row per model and series, and `--skip-published` only skips samples published under the same label.

These are observations. The bench does not compare the app with an expected version, and one results folder may hold samples from several deployments, for example before and after an app update or a changed model setting. Decide in your own process which samples belong together, and label or filter them when you publish.

## Plan a campaign

1. **List the models and baselines.** Compare each build with the others in its family at similar sizes, and with a higher-precision build or the vendor's release where one fits in memory. A score alone says little.
2. **Choose a core fixture set.**
   - Prefer fixtures that already have results for the rows you will compare against.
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

- Use one results folder per model. Repeating a command resumes it, and a sample that already has a record is not run again.
- Pass `--clear-prompt-cache` when timings matter.
- Keep failed and infrastructure outcomes. Never retry a wrong answer to get a pass.
- Between runs, `tools/storage.py` lists caches and failed guests that can be removed.

## Publish

Follow [Publish results](publishing.md). For a campaign, also publish:

- which server version and settings each row ran on, and what you did to keep them fixed;
- how rows from different server versions were shown to be comparable, if you show them together;
- the sampling rule and the fixtures it was decided on, if settings were chosen by testing.
