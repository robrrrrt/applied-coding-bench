# Troubleshooting

- **Endpoint rejects a request:** check the Messages API, authentication scheme, model ID, streaming behavior, and supported reasoning parameters. Choose an explicit configuration for unsupported controls; the runner does not silently remove them.
- **Managed backend refused because oMLX is installed:** use the `installed` backend and start the server from the app.
- **Managed service port is occupied:** stop the competing service yourself, or use the `installed` backend to reuse it. The bench never kills unrelated processes.
- **Server error recorded as skipped (a memory-guard abort, or an empty reply after a Metal out-of-memory in the oMLX log):** the attempt is not counted. Free memory or lower `--max-concurrent-requests`, then run those fixtures into a new results directory.
- **The installed oMLX server is busy:** pause other clients.
- **oMLX configuration differs from the run definition:** the error names each setting. Change them in oMLX, or pass `--configure revert` or `--configure keep`. See [model configuration](configuration.md).
- **Settings were not restored after a killed run:** the previous values are in `previous-settings-*.json` in the results directory.
- **Disk is filling up:** preview with `python3.12 tools/storage.py --results runs`, then add `--apply`. See [Storage](environment.md#storage).
- **Guest qualification fails:** inspect the starter and reference grader output. Do not begin scoring until the intended starter failure and reference success are verified on every target.
- **An attempt was interrupted:** preserve its directory. Resume only matching completed records automatically; unresolved evidence needs inspection and a fresh attempt location.
- **No cloud timing is shown:** the fixture has no measured cloud completion in the result index.

Inspect per-attempt evidence and the effective policy before changing model or environment settings. Changed execution configurations belong in fresh result directories.
