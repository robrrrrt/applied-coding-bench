# Publish results

Published results live in a separate repository, [applied-coding-bench-results](https://github.com/robrrrrt/applied-coding-bench-results), which groups runs into campaigns and serves the [comparison site](https://robrrrrt.github.io/applied-coding-bench-results/). Keeping them apart means results and campaign details never mix with the benchmark code, fixtures or grading. This repository's own Pages address forwards there.

The export keeps an allowlist of fields: outcomes, grades, timing, limits, token use, policy and evidence hashes. It never includes connection settings, credentials, raw replies, reasoning or transcripts. Each sample has a stable identity (model, fixture, version, sample number, series label and profile), so importing again replaces the snapshot without duplicating samples, and two run folders that disagree about the same sample are rejected.

## Export, build and check

Give the generator a results folder with `--results`; it reads `runs/<run>/fixture-results.json` and `campaigns/<campaign>/…/fixture-results.json`:

```sh
python3.12 tools/bench.py report --config my-model.json --results runs/my-model
python3.12 tools/public_site.py --results ../my-results --import-results runs/my-model/matrix.json --into campaigns/2026-12/R2/runs/my-model
python3.12 tools/public_site.py --results ../my-results --out ../my-results/site --source-base https://github.com/me/my-results/blob/main/
python3.12 -m http.server 8080 --directory ../my-results/site
python3.12 tools/bench.py run --config my-model.json --results runs/my-model --skip-published --published ../my-results
```

Imports go through the export allowlist. The generator writes only that folder's `RESULTS.md` and the site. Run without `--results`, it rebuilds this repository's fixture catalog and the forwarding page. Review an export before committing it with the regenerated `RESULTS.md`. `--source-base` sets where the site's run-record links point. Record which commit of this repository built a site, since the records and their grading belong to it. The page files (`index.html`, `app.js`, `leaderboard.js`, `style.css`) come from this repository's `web/` folder unless the results folder has its own `web/` copy of a file, so a results repository can change its page without a new harness commit; `data.json` always comes from the generator.
