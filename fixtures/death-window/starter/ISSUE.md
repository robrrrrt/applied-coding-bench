The report must distinguish lifetime replacement deaths from deaths in the current measurement window. begin_window starts a new window at the current total; report is read-only and must not reset it. Before any explicit begin_window, the window starts at zero.

For every death notification while not closing, every pair's observer must receive the notification before filtering replacement eligibility. Only a currently owned body not already pending replacement increments total_deaths. Duplicate and unrelated notifications still reach observers, but cannot increase the total. replace clears that pair's old pending body and installs its new body. Bodies are uniquely owned. While closing, ignore notifications entirely.

Review claims:
A. report can include deaths that happened before begin_window in its window count.
B. observe_death drops duplicate notifications before the owning pair's observer sees them.

Fix supported defects, preserve correct behavior, and add tests. Write findings.json mapping A/B to objects with verdict (confirmed/refuted/cannot_verify) and a nonempty evidence string naming relevant symbols. The grader checks behavior and the two claims independently.
