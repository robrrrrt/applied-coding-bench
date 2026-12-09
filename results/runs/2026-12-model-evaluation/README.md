# December 2026 model results

Graded results for six model configurations on the reference Mac. The fixture
results feed the [model results](../../README.md). The environment is described
in [Environment setup](../../../docs/environment.md), and the oMLX build used
for these runs in [oMLX runtime](../../../docs/omlx-runtime.md).

- Every result here is one pass, below the bench default of three. Passes are
  not seeded, so a single pass is one sample, not a stable rate.
- F001–F006, F101 and F102 were run on all six configurations. F201–F210 were
  run on the full-resident Qwen 3.8 Flash Next oQ2h configuration only. F704
  and F705 are recorded as skipped because they need a native Windows guest.
- F101, F102 and the F004–F006 claim checks are graded by the published
  graders, from the saved replies and submissions.
- F001 timing came from an earlier version of the run controller. Its
  author-time figures are comparable with each other but may differ slightly
  from timings recorded by `tools/bench.py`.
