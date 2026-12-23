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
def delayed():
    a=m.Accounting(); a.begin_frame(10); a.select_pair("old")
    x=a.begin_query(9); a.select_pair("new"); y=a.begin_query(3)
    a.begin_frame(11); a.select_pair("replacement")
    assert a.end_query(y,7)=={"frame":10,"pair":"new","tile":3,"hits":7}
    assert a.end_query(x,2)=={"frame":10,"pair":"old","tile":9,"hits":2}
check("delayed_identity_and_out_of_order_completion", delayed)
def planner():
    a=m.Accounting(); a.begin_frame(1); a.planner_work(8); assert a.end_frame()==8
    a.begin_frame(2); a.select_pair("a"); a.planner_work(3); a.select_pair("b"); a.planner_work(5)
    assert a.end_frame()==8
    a.begin_frame(3); assert a.end_frame()==0
check("current_frame_planner_delta", planner)
def tokens():
    a=m.Accounting(); a.begin_frame(1); a.select_pair("p"); x=a.begin_query(3); y=a.begin_query(4)
    assert x!=y; a.end_query(x,1)
    for invalid in [x, "missing"]:
        try: a.end_query(invalid,2)
        except KeyError: pass
        else: raise AssertionError("unknown/completed token accepted")
    assert len(a.records)==1
    assert a.end_query(y,9)["tile"]==4
check("token_lifecycle", tokens)

STARTER_SYMBOLS=['Accounting', 'begin_frame', 'begin_query', 'end_frame', 'end_query', 'planner_work', 'select_pair']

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
print(json.dumps({"grader_version":"frame-attribution/1", "checks":checks,"details":details,"passed":passed}))
sys.exit(0 if passed else 1)
