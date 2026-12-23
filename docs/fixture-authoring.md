# Fixture authoring

Give each fixture a stable numeric ID, a slug and a group in [catalog.json](../fixtures/catalog.json), and a one-paragraph description in [documentation.json](../fixtures/documentation.json). Explain why it matters in the `WHY` table of `tools/public_site.py`.

## Coding fixtures

Add `fixtures/<slug>/` with a `starter/` repository whose `ISSUE.md` is the prompt, an independently written `grade.py`, and a `reference.patch`. List the targets (`linux`, `darwin`) in the catalog. The grader receives the patched tree and prints a JSON object with `checks`, `details` and `passed`; report independent checks separately where that is safe. Test the defect, its boundaries and the behavior that must stay correct, not the reference's exact text. The author never receives the grader or reference.

Qualify the starter and the reference on every target with `tools/preflight.py`: the starter must fail and the reference must pass.

## Response fixtures

Add `fixtures/<slug>/fixture.json` and its prompts:

```json
{
  "architecture": "Linux x86-64 / glibc ABI; direct response, no guest",
  "questions": [
    {"id": "answer", "format": "facts", "prompt": "prompts/answer.md",
     "expected": {"K1": "1", "K2": "-1"}}
  ]
}
```

- `facts` questions expect one `KEY: value` line per expected key.
- `verdict` questions expect a final `ANSWER:` line, with the expected verdict as a string.

Every question uses the shared [system prompt](../fixtures/response-system.txt). Fixtures run offline by default. Response fixtures also set `internet` to `off` in their catalog overrides, so a custom profile cannot turn it on for them. Prompts must be original or freely licensed; never quote private source.

## Versions and checks

Change a fixture's version when its prompt, grading or scored controls change; wording and display changes don't need one. Run `python3.12 -m unittest discover -s tests` and `python3.12 tools/public_site.py`, then inspect the generated pages before you submit.
