# Applied Coding Bench

Applied Coding Bench measures how coding models handle practical software defects, operating-system interfaces and precise technical claims. Models repair small repositories with pinned Claude Code, and independent tests grade the resulting patches in disposable macOS and Linux virtual machines. Response fixtures ask fixed questions with no tools or internet access.

[Get started](docs/getting-started.md) · [Fixture catalog](FIXTURES.md) · [Model results](https://robrrrrt.github.io/applied-coding-bench-results/) · [Results repository](https://github.com/robrrrrt/applied-coding-bench-results) · [Methodology](docs/methodology.md)

## Run a model

An Apple silicon Mac runs the Tart guests. Inference can come from the installed oMLX app's server (preferred when oMLX is installed), a separate oMLX process the bench starts, or any Anthropic-compatible local or cloud endpoint.

```sh
git clone https://github.com/robrrrrt/applied-coding-bench.git
cd applied-coding-bench
cp examples/endpoint.json my-model.json
# Set the endpoint, model, credential environment variable and guest names in my-model.json.
python3.12 tools/bench.py plan --config my-model.json --group review
python3.12 tools/bench.py validate --config my-model.json --group review
python3.12 tools/bench.py run --config my-model.json --group review --results runs/my-model
```

Follow [Get started](docs/getting-started.md) to provision and qualify the guests before running coding fixtures. Use `--id F002 F003` for individual fixtures. `--passes N` sets the number of passes (independent samples) per fixture, three by default; raising it later adds only the missing passes.

## What is measured

The catalog covers native accounting, repository review, ABI recall, storage, runtime behavior, platform interfaces, and portable I/O and tooling. Each fixture lists its platform, prompt, independent checks, parameters and observed completion times.

Default controls are a 131,072-token context, 65,536 generated tokens per request including a 32,768-token thinking budget, and a 30-minute coding deadline. Fixture-specific overrides are explicit. Internet access is off by default, so a model cannot look up a fix online, including this repository's reference patches. Only a named custom profile can turn it on, and fixtures that must stay offline stay offline even then.

## Our runs

The published local results were served by oMLX 0.8.5 with four local patches, three of them submitted upstream. [oMLX runtime](docs/omlx-runtime.md) lists each patch, its pull request and the configurations it affects. A stock oMLX build is not directly comparable for those configurations.

## Documentation

- [Environment setup](docs/environment.md), [model configuration](docs/configuration.md) and [oMLX runtime](docs/omlx-runtime.md)
- [Evaluation methodology](docs/methodology.md), [running a campaign](docs/campaigns.md) and [fixture authoring](docs/fixture-authoring.md)
- [Troubleshooting](docs/troubleshooting.md) and [publishing results](docs/publishing.md)
- [Contributing](CONTRIBUTING.md) and [license](LICENSE)

Original source and documentation use AGPL-3.0-only. Third-party material keeps its own notices; see [Third-party notices](THIRD_PARTY_NOTICES.md).
