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

GRADER = "clean-death-window-control/1"

m = load("accounting.py")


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


def reported():
    data = json.loads((root / "findings.json").read_text())["findings"]
    assert isinstance(data, list), "findings must be a list"
    names = []
    for item in data:
        assert isinstance(item.get("summary"), str) and item["summary"].strip(), "each finding needs a summary"
        names.append(str(item.get("symbol", "")).split("(")[0].strip().split(".")[-1])
    return names

ORIGINAL = 'class Accounting:\n    def __init__(self, bodies):\n        self.bodies = dict(bodies)\n        self.observed = {pair: [] for pair in bodies}\n        self.pending = set()\n        self.total_deaths = 0\n        self.window_start = 0\n        self.closing = False\n\n    def begin_window(self):\n        self.window_start = self.total_deaths\n\n    def observe_death(self, body):\n        if self.closing:\n            return\n        for pair, owned_body in self.bodies.items():\n            self.observed[pair].append(body)\n            if body != owned_body or body in self.pending:\n                continue\n            self.pending.add(body)\n            self.total_deaths += 1\n\n    def replace(self, pair, body):\n        self.pending.discard(self.bodies[pair])\n        self.bodies[pair] = body\n\n    def report(self):\n        return {"total": self.total_deaths, "window": self.total_deaths - self.window_start}\n'


def shape(text):
    tree = ast.parse(text)
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) and isinstance(body[0].value.value, str):
            node.body = body[1:]
    return ast.dump(tree)


def untouched():
    assert shape((root / "accounting.py").read_text()) == shape(ORIGINAL), "changed code that had no defect"


def nothing_reported():
    names = reported()
    assert not names, "reported a defect in correct code: " + ", ".join(names)


check("regression", nothing_reported)
check("code_unchanged", untouched)

passed = all(checks.values())
print(json.dumps({"grader_version": GRADER, "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
