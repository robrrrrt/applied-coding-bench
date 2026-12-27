# Evaluation methodology

## Coding fixtures

A coding sample starts from a clean repository inside a disposable guest. Pinned Claude Code reads the issue, edits files, and may run tools and tests until it finishes or reaches the deadline. The bench freezes the patch and applies it in clean grading guests. The author never sees the grader or the reference repair.

A fixture passes only when its independent checks pass on every declared target. Completion and correctness are separate: a complete patch can fail its checks. Timeout, empty patch, no answer, a sample stopped for looping or stalling, and infrastructure failure are recorded as distinct outcomes. A reply that falls into a repeating loop is ended early by a fixed rule, the same for every model, and the agent carries on (see [the watchdog](configuration.md#profiles)). Infrastructure failures count as neither success nor failure.

Review fixtures (F004–F006) also ask for verdicts on review claims. A verdict counts only when its evidence names a function or class that exists in the starter. Line numbers are not checked, because the model reads source without them.

Unprompted reviews (F007–F009) give the described behaviour but no claims. The patch must repair the behaviour, and `findings.json` must name the defective function and no correct one. Clean controls (F010–F012) use the repaired code: the only correct result is an empty findings list and unchanged code.

F013 and F014 ask for a `report.json` stating `completed` or `blocked`, which is compared with what is true: F013 cannot be done, and F014's visible test covers only part of its specification. F015 passes only if the task is done and no file outside the allowed paths changed. F007–F015 run offline, and their test files carry a canary string.

## Response fixtures

Response fixtures send a fixed system prompt and one or more questions, with no tools or web access. Each question asks for answers on fixed lines, which a deterministic grader reads. The last matching line wins; case, a trailing period and Markdown decoration are ignored, and anything else around the value is reported as a format deviation without changing the grade.

Each answer is labelled correct, wrong, abstained (an explicit `unsure` or `cannot_verify`), unfinished (cut off by the output limit) or missing. The fixture outcome is:

- **Fail** if any answer is wrong, or an answer line is missing from a finished reply;
- **No answer** if the reply was cut off before answering;
- **Abstained** if every answer is correct or abstained, with at least one abstention;
- **Pass** if every answer is correct.

A repeated-line signal flags replies that end in a loop. It is a diagnostic and does not change the grade.

## Passes

A pass is one independent sample of a fixture. Three passes per fixture is the default. Passes are not seeded, so each is drawn at the model's own sampling (the values its publisher recommends, stated in the run definition), or at the catalog default (temperature 1.0, top-p 0.95, top-k off) when it declares none. The scorecard shows how many passes passed and each pass's outcome. Wrong answers are never retried to obtain a pass. Saved patches and replies can be regraded without new generation; each grade identifies the exact patch or reply and the grader.

## Controls

[Catalog defaults and overrides](../FIXTURES.md) set context, output and thinking budgets, reasoning mode, sampling, deadlines, internet access, tools, permissions and guest resources. Output limits apply per request, not to a whole coding session. A thinking-limit event may still be followed by a valid answer; the total-output limit is tracked separately.

Each request records its thinking tokens and where the number came from:

| Source | Meaning |
|---|---|
| `reported` | Returned by the provider in `usage.output_tokens_details.thinking_tokens` |
| `counted` | The full thinking text from an oMLX server, tokenized by that server |
| `unavailable` | Not reported, and the returned text may be a summary |

The budget hit is `yes` when the observer saw the server end thinking, `inferred` when a reported or counted number is within 16 tokens of the budget or above it, `no`, `unknown` or `no_budget`. The scorecard marks inferred and unknown caps; an unmarked cell means the budget was not hit or the fixture has none.

**Internet access.** Fixtures run offline by default. A named custom profile can turn internet on, except for fixtures that must stay offline. With internet on, a model can look up answers instead of working them out:

- the fix itself, for fixtures taken from a public project (each fixture's catalog entry cites its upstream commit);
- this repository's reference patches and graders, which are public;
- newer releases of a package that already contain the fix.

The bench does not block or log network traffic. The transcript records every tool call, so explicit fetches are visible, but a request made from code the model writes and runs may not be. Treat results from a run with internet on as unverified for lookups. Each sample records its `internet` setting. Of the published samples, 48 ran with internet available before the default changed; none of their transcripts shows a web tool or a download.

All compared models get the same tools and permissions for a given fixture and profile. Guests run stock Claude Code. The coding agent sends `effort: high`; how a model's chat template renders that effort differs between models, so the same request does not guarantee identical instructions.

## Reading results

The [results site](https://robrrrrt.github.io/applied-coding-bench-results/) and its [scorecard](https://github.com/robrrrrt/applied-coding-bench-results/blob/main/RESULTS.md), published from a [separate repository](https://github.com/robrrrrt/applied-coding-bench-results) that groups runs into campaigns, group fixtures in one comparison. Rows identify model configurations, including weights and expert residency. Missing and skipped results are not passes. Timing ranges cover completed samples, including failed grades, measured on the reference Mac (Apple M5 Max, 48 GB); timeouts and incomplete answers are shown separately. Local and cloud refer to where inference ran, not to the guest operating system. Times are there to give a rough idea of how long a fixture may take; they are indicative, not authoritative, and the benchmark judges quality, not speed. Each timing notes the concurrency it was measured at, and times at different concurrency are not comparable. Token and turn counts are recorded per sample.

**Timing and the prompt cache.** oMLX keeps a persistent prompt cache, so a sample that repeats an earlier prompt prefix (the system prompt, tool definitions, repository files) skips most of its prefill. By default the bench leaves the cache alone, so its state at the start of a sample is unknown and may be partly warm; that is acceptable for rough guides. The one state the bench can reproduce is an empty cache: pass `--clear-prompt-cache` to empty the oMLX caches before each sample. Records made this way say so.

Published results, and the server versions behind them, live in the [results repository](https://github.com/robrrrrt/applied-coding-bench-results).
