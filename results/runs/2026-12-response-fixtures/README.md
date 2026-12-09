# December 2026 response fixtures

Graded results for F103–F108 on six model configurations on the reference Mac.
The results feed the [model results](../../README.md). The environment is described
in [Environment setup](../../../docs/environment.md), and the oMLX build used
for these runs in [oMLX runtime](../../../docs/omlx-runtime.md).

- Every result here is one pass, below the bench default of three. Passes are
  not seeded, so a single pass is one sample, not a stable rate.
- The server allowed four requests at once. Timings therefore depend on what
  else was in flight and should not be compared with runs at other concurrency.
- An attempt that ended in a server error, such as an oMLX memory-guard abort,
  is not a model result. Those attempts were run again, and only the completed
  attempts are recorded.
- The last two Qwen 3.8 MLX 4-bit attempts (F103 and F107) ran after the host
  was restarted, with the GPU memory limit (`iogpu.wired_limit_mb`) at the
  macOS default instead of the 46694 MB used for the rest.
