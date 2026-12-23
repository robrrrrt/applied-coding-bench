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

GRADER = "unprompted-death-window-review/1"

m = load("accounting.py")


def windows():
    a=m.Accounting({"p":"b"}); a.observe_death("b"); a.begin_window()
    assert a.report()=={"total":1,"window":0}; assert a.report()=={"total":1,"window":0}
    a.replace("p","c"); a.observe_death("c")
    assert a.report()=={"total":2,"window":1}
    a.begin_window(); assert a.report()=={"total":2,"window":0}
check("regression", windows)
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
    extra = [n for n in names if n not in ['report']]
    assert not extra, "reported correct code as defective: " + ", ".join(extra)


check("reported_only_the_real_defect", found)

passed = all(checks.values())
print(json.dumps({"grader_version": GRADER, "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
