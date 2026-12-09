# Publish results

Public results live under `results/runs/<run-id>/fixture-results.json`. The export keeps an allowlist of fields: outcomes, grades, timing, limits, token use, policy and evidence hashes. It never includes connection settings, credentials, raw replies, reasoning or transcripts.

```sh
python3.12 tools/bench.py report --config my-model.json --results runs/my-model
python3.12 tools/public_site.py --import-results runs/my-model/matrix.json --run-id my-model
python3.12 tools/public_site.py
python3.12 -m http.server 8080 --directory site
```

The generator builds the fixture catalog, the grouped Markdown scorecard and the static comparison site from the same records. Each sample has a stable identity (model, fixture, version and sample number), so importing again replaces the snapshot without duplicating samples, and two run folders that disagree about the same sample are rejected.

Review the export, then commit it with the generated Markdown. The Pages workflow runs the tests, builds the site and deploys it after a push to `main`; set GitHub Pages to deploy from **GitHub Actions** in the repository settings. Forks publish to their own Pages site. No inference runs in CI.
