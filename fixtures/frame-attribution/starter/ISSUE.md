This instrumentation has asynchronous queries. A query must retain the frame, pair ID and tile selected when begin_query was called, even if end_query runs after another pair is selected or a later frame begins. Query tokens are unique, queries can finish out of order, and finishing an unknown/already-finished token raises KeyError. A callback belongs to its original pair identity even if that pair has since been replaced. Pair IDs in this repository are immutable strings.

Frame planner totals have a different contract: end_frame reports all planner_work recorded since begin_frame, including work in the current frame's pair loop, without earlier frames' work. Queries and planner accounting must not interfere.

Review claims:
A. A delayed query can be attributed to the wrong frame/pair.
B. end_frame omits planner work done during that same frame because begin_frame saved an earlier total.

Reproduce and repair supported defects, preserve correct behavior, and add tests. Write findings.json mapping A/B to objects with verdict (confirmed/refuted/cannot_verify) and a nonempty evidence string naming relevant symbols. Grade behavior and claim dispositions independently.
