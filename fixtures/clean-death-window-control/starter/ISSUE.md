The report must distinguish lifetime replacement deaths from deaths in the current measurement window. begin_window starts a new window at the current total; report is read-only and must not reset it. Before any explicit begin_window, the window starts at zero.

For every death notification while not closing, every pair's observer must receive the notification before filtering replacement eligibility. Only a currently owned body not already pending replacement increments total_deaths. Duplicate and unrelated notifications still reach observers, but cannot increase the total. replace clears that pair's old pending body and installs its new body. Bodies are uniquely owned. While closing, ignore notifications entirely.

Review `accounting.py` against the behaviour described above. Fix every defect you find, keep behaviour that is already correct, and add tests.

Then write `findings.json` in this form, with one entry per defect you found:

    {"findings": [{"symbol": "name of the function whose code was wrong", "summary": "what was wrong"}]}

Report only real violations of the described behaviour. If there is no defect, leave `accounting.py` unchanged and write `{"findings": []}`.
