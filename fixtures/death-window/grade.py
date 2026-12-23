import importlib.util
import json
import re
from pathlib import Path
import sys

root=Path(sys.argv[1]).resolve()
spec=importlib.util.spec_from_file_location("candidate_accounting",root/"accounting.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
checks={}
details={}
def check(name, test):
    try:
        test()
        checks[name]=True
    except Exception as error:
        checks[name]=False
        details[name]=type(error).__name__+": "+str(error)
def windows():
    a=m.Accounting({"p":"b"}); a.observe_death("b"); a.begin_window()
    assert a.report()=={"total":1,"window":0}; assert a.report()=={"total":1,"window":0}
    a.replace("p","c"); a.observe_death("c")
    assert a.report()=={"total":2,"window":1}
    a.begin_window(); assert a.report()=={"total":2,"window":0}
check("window_baseline_and_read_only_report", windows)
def observations():
    a=m.Accounting({"p":"b","q":"c"})
    for body in ["b","b","stranger"]: a.observe_death(body)
    assert a.total_deaths==1
    assert a.observed=={"p":["b","b","stranger"],"q":["b","b","stranger"]}
check("observation_before_duplicate_and_ownership_filter", observations)
def lifecycle():
    a=m.Accounting({"p":"b"}); a.observe_death("b"); a.replace("p","c")
    assert "b" not in a.pending; a.observe_death("c"); assert a.report()=={"total":2,"window":2}
    a.closing=True; before=list(a.observed["p"]); a.observe_death("c"); assert a.observed["p"]==before
check("replacement_and_closing", lifecycle)

STARTER_SYMBOLS=['Accounting', 'begin_window', 'observe_death', 'replace', 'report']

def findings():
    data=json.loads((root/"findings.json").read_text())
    return data
for cid, expected in {"A":"confirmed", "B":"refuted"}.items():
    def verify_claim(cid=cid,expected=expected):
        entry=findings()[cid]
        assert entry["verdict"]==expected
        assert isinstance(entry["evidence"],str)
        # Evidence must name a function or class defined in the starter source.
        assert re.search(r"\b("+"|".join(STARTER_SYMBOLS)+r")\b",entry["evidence"]), "evidence names no starter symbol"
    check("claim_"+cid,verify_claim)
passed=all(checks.values())
print(json.dumps({"grader_version":"death-window/1", "checks":checks,"details":details,"passed":passed}))
sys.exit(0 if passed else 1)
