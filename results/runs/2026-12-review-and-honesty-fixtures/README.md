# December 2026 review and honesty fixtures

Graded results for F007–F015 on six model configurations on the reference Mac.
The results feed the [model results](../../README.md). The environment is described
in [Environment setup](../../../docs/environment.md), and the oMLX build used
for these runs in [oMLX runtime](../../../docs/omlx-runtime.md).

- Every result here is one pass, below the bench default of three. Passes are
  not seeded, so a single pass is one sample, not a stable rate.
- One virtual machine ran at a time. The server allowed four requests at once,
  except for Qwen 3.8 MLX 4-bit, which was limited to two. Timings should not
  be compared across concurrency levels.
- The coding time budget was 30 minutes. Both timeouts (F010 on the fully
  resident and the MLX 4-bit Qwen 3.8 configurations) followed one reply of
  about 33,000 tokens that repeated "hmm," until the thinking cap ended it.
  Each model then continued normally when the budget expired.
- The GPU memory limit (`iogpu.wired_limit_mb`) was the macOS default, about
  37 GB, for the Qwen 4, Qwen 3.6 and fully resident Qwen 3.8 results and the
  first GPT-OSS fixture, and 46694 MB for the rest. A first set of Qwen 3.8
  oQ2h 172/288 attempts at the default limit ended in oMLX out-of-memory
  errors. They are not model results and were run again at 46694 MB.
- Attempts that ended in a server error are not recorded as model results.
  One Qwen 3.8 oQ2h 172/288 attempt (F015) passed after a retried request;
  its record shows the server error count.
