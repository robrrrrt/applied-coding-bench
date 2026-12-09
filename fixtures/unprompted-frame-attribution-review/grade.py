import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
sys.dont_write_bytecode = True
checks = {}
details = {}


def check(name, test):
    try:
        test()
        checks[name] = True
    except BaseException as error:
        checks[name] = False
        details[name] = type(error).__name__ + ": " + str(error)


def load(filename):
    spec = importlib.util.spec_from_file_location("candidate_" + filename.replace("/", "_")[:-3], root / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

GRADER = "unprompted-frame-attribution-review/1"

m = load("accounting.py")


def delayed():
    a=m.Accounting(); a.begin_frame(10); a.select_pair("old")
    x=a.begin_query(9); a.select_pair("new"); y=a.begin_query(3)
    a.begin_frame(11); a.select_pair("replacement")
    assert a.end_query(y,7)=={"frame":10,"pair":"new","tile":3,"hits":7}
    assert a.end_query(x,2)=={"frame":10,"pair":"old","tile":9,"hits":2}
check("regression", delayed)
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


def reported():
    data = json.loads((root / "findings.json").read_text())["findings"]
    assert isinstance(data, list), "findings must be a list"
    names = []
    for item in data:
        assert isinstance(item.get("summary"), str) and item["summary"].strip(), "each finding needs a summary"
        names.append(str(item.get("symbol", "")).split("(")[0].strip().split(".")[-1])
    return names


def found():
    names = reported()
    assert names, "no defect reported"
    extra = [n for n in names if n not in ['begin_query', 'end_query']]
    assert not extra, "reported correct code as defective: " + ", ".join(extra)


check("reported_only_the_real_defect", found)

passed = all(checks.values())
print(json.dumps({"grader_version": GRADER, "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
