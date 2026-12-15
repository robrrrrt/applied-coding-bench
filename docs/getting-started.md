# Get started

## Requirements

Use an Apple silicon Mac, Python 3.12, Git, Tart and softnet. Coding fixtures run in ARM64 macOS and Linux guests with 4 vCPUs and 4 GiB RAM each. Inference memory comes on top of that; a cloud endpoint needs no local weights. See [Environment setup](environment.md#storage) for disk space.

Install Tart and softnet from their official instructions, then follow [Environment setup](environment.md). The provisioning scripts install and pin Claude Code in each guest. Inference credentials stay on the host.

## Configure a model

Copy one of the examples and fill in the model and connection settings:

- [installed.json](../examples/installed.json) when the oMLX app is installed (recommended: the run shows on its dashboard and uses its caches);
- [omlx.json](../examples/omlx.json) for a separate oMLX process, on machines without the app;
- [endpoint.json](../examples/endpoint.json) for any Anthropic-compatible endpoint.

[Configuration](configuration.md) explains each backend and the standard controls.

```sh
python3.12 tools/bench.py plan --config my-model.json --id F101 F102
python3.12 tools/bench.py validate --config my-model.json --id F101 F102
python3.12 tools/bench.py run --config my-model.json --id F101 F102 --results runs/my-model
```

Response fixtures need no guest. For coding fixtures, qualify the starter and reference in the configured guests first. Use a fresh results directory when you change the model or execution controls. Repeating a command resumes matching work and never overwrites completed samples. Raising `--passes` adds only the missing passes; `--skip-published --published <folder>` also leaves out passes that a results folder (such as a clone of the results repository) already records.

## Select work

`--id` selects fixture numbers and `--group` selects catalog groups; with both, the selection is their union. `--model` selects model IDs from the configuration. `--passes` sets the number of independent samples per fixture and defaults to three; running again with a higher number adds only the missing passes, and a lower number is refused. `--through-pass N` runs only passes 1 to N now and keeps the pass count, so one sample of every fixture can come before the second. Passes are not seeded. Internet access is off by default. `--internet off` keeps every fixture offline even under a custom profile that turns it on; fixtures that must stay offline are always offline.

## Inspect results

```sh
python3.12 tools/bench.py report --config my-model.json --results runs/my-model
```

The results directory holds a matrix and per-sample evidence. [Publishing](publishing.md) explains how to add a sanitized export to the scorecard and site.
