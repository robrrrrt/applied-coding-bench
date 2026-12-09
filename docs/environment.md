# Environment setup

The host is an Apple silicon Mac. macOS and Linux coding tasks both run in disposable Tart guests with the same agent and permissions for a given fixture. Host folders are not mounted into authoring guests. The model is reached through a restricted host gateway, and provider credentials are never copied into a guest.

## Components

[environment.json](../environment/environment.json) pins the environment behind the published results: Claude Code **2.1.332**, Tart **2.42.0**, softnet **0.26.0**, controller Python **3.12.16**, the upstream macOS and Ubuntu image digests, the four prepared guests with their toolchains and disk hashes, the patched oMLX source and the reference hardware (Apple M5 Max, 48 GB). [platforms.json](../environment/platforms.json) and [catalog-toolchains.json](../environment/catalog-toolchains.json) specify the compilers, interpreters, SDKs and agent installed in each guest. Record your own versions and hashes when you prepare another machine.

## Provision guests

Create the guests from the pinned images:

```sh
python3.12 tools/provision.py linux --name acb-linux --results runs/setup/linux
python3.12 tools/provision.py darwin --name acb-darwin --results runs/setup/darwin
python3.12 tools/provision_catalog_tools.py linux --base acb-linux --name acb-linux-tools --results runs/setup/linux-tools
python3.12 tools/provision_catalog_tools.py darwin --base acb-darwin --name acb-darwin-tools --results runs/setup/darwin-tools
```

`acb-linux` and `acb-darwin` serve most fixtures; the `-tools` guests add compilers that a few fixtures need, and the catalog names them in those fixtures' overrides. Set `linux_base` and `darwin_base` in your configuration. Provisioning runs no inference.

If you already have guests under other names, rename them in place with `tart rename OLD NEW` rather than cloning them; a clone doubles their disk use.

## Qualify fixtures

Before scoring a coding fixture, check that its starter shows the defect and its reference repair passes, on every target:

```sh
python3.12 tools/preflight.py percentile-accounting --linux-base acb-linux --darwin-base acb-darwin --results qualification/percentile-accounting
```

Point `environment.qualification` at the folder that holds each fixture's `summary.json`. F001 also needs the patched oMLX source from `tools/omlx_build.py source` (see [oMLX runtime](omlx-runtime.md)), passed as `--omlx-source`.

After qualification, record the guest bytes and fixture and grader fingerprints:

```sh
python3.12 tools/environment_lock.py --config my-model.json --output environment.local.json
```

This hashes the guest disks and loads no model. Make a new lock after changing a guest or a qualification input.

## Verify

`bench.py validate --config ...` checks the configuration, guest qualification and supported controls without loading a model. Before a scored run, the managed backend also verifies the model settings and the thinking-to-answer transition, and the installed backend checks the saved oMLX settings.

Don't change global memory settings as part of setup. Choose a deployment that fits your machine and record its expert residency.

## Storage

| Item | Size | Kept |
|---|---|---|
| Guest bases (`~/.tart/vms`): `acb-linux`, `acb-darwin` and the two `-tools` guests | about 180 GiB together | Until you delete them; reused by every run |
| Model checkpoints | 10–60 GiB each | Wherever you keep them |
| Disposable guests (`acb-<hex>`) | grow from a clone of a base | Deleted after each attempt |
| Managed oMLX runtime cache (`<results>/runtime/<model>/<id>/cache`) | can reach tens of GiB per run | Deleted automatically once that server has stopped |
| oMLX app cache (`~/.omlx/cache`) for the installed backend | set in oMLX | Never touched by the bench unless you pass `--clear-prompt-cache`; its size before and after each attempt is recorded. It persists across restarts, so earlier attempts can speed later ones; recorded times are rough guides (see [timing](methodology.md#reading-results)) |
| Evidence (records, transcripts, patches, replies, logs, diagnostics) | small | Always kept |

Plan for the guest bases, your checkpoints and the peak cache of one run.

**Failed guests.** When an attempt or grade is interrupted, the bench saves diagnostics (guest state, host memory and the Tart log) in the attempt's `diagnostics/` folder and then deletes the guest. To keep the guest for inspection, run with `--keep-failed-guests`; `tools/guest_diagnostics.py --show/--boot/--release ATTEMPT_DIR` then inspects or deletes it.

**Caches.** `--keep-caches` keeps the managed runtime cache after the server stops, for investigation.

**Cleanup.** `tools/storage.py` lists what can be removed and frees it only with `--apply`:

```sh
python3.12 tools/storage.py --results runs
python3.12 tools/storage.py --results runs --apply
```

It removes only runtime caches in folders the bench created (they carry a `.acb-owned` marker) and stopped guests the bench retained after a failure. It skips anything in use: a runtime whose process is still running, a results folder locked by a running bench, or a running guest. It never removes evidence, model files, guest bases or `~/.omlx`.
