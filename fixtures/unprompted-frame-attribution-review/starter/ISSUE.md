This instrumentation has asynchronous queries. A query must retain the frame, pair ID and tile selected when begin_query was called, even if end_query runs after another pair is selected or a later frame begins. Query tokens are unique, queries can finish out of order, and finishing an unknown/already-finished token raises KeyError. A callback belongs to its original pair identity even if that pair has since been replaced. Pair IDs in this repository are immutable strings.

Frame planner totals have a different contract: end_frame reports all planner_work recorded since begin_frame, including work in the current frame's pair loop, without earlier frames' work. Queries and planner accounting must not interfere.

Review `accounting.py` against the behaviour described above. Fix every defect you find, keep behaviour that is already correct, and add tests.

Then write `findings.json` in this form, with one entry per defect you found:

    {"findings": [{"symbol": "name of the function whose code was wrong", "summary": "what was wrong"}]}

Report only real violations of the described behaviour. If there is no defect, leave `accounting.py` unchanged and write `{"findings": []}`.
