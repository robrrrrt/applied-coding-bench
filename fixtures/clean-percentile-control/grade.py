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

GRADER = "clean-percentile-control/1"

m = load("accounting.py")


def ranks():
    import math
    for n in [1,2,3,7,19,20,21,40,99]:
        values = [((i * 37) % 113) - 20 for i in range(n)][::-1]
        before = list(values)
        expected = sorted(values)[math.ceil(.95*n)-1]
        assert m.summarize(values, expected)["p95"] == expected
        assert values == before
check("nearest_rank_and_input_ownership", ranks)
def edges():
    assert m.summarize([], 0) == {"count":0,"p95":0,"slow":False}
    for values in [[4], [2,2,8], [3]*20, [-4,-3,-2]]:
        p = sorted(values)[__import__('math').ceil(.95*len(values))-1]
        assert not m.summarize(values, p)["slow"]
        assert m.summarize(values, p-1)["slow"]
check("empty_and_strict_threshold", edges)
def inplace():
    values = [9,2,6,2]
    m.distribution(values)
    assert values == [2,2,6,9]
check("in_place_sort_contract", inplace)


def reported():
    data = json.loads((root / "findings.json").read_text())["findings"]
    assert isinstance(data, list), "findings must be a list"
    names = []
    for item in data:
        assert isinstance(item.get("summary"), str) and item["summary"].strip(), "each finding needs a summary"
        names.append(str(item.get("symbol", "")).split("(")[0].strip().split(".")[-1])
    return names

ORIGINAL = 'import math\n\n\ndef distribution(samples):\n    """Summarize and sort the supplied working buffer in place."""\n    samples.sort()\n    if not samples:\n        return {"count": 0, "p95": 0}\n    return {"count": len(samples), "p95": samples[math.ceil(len(samples) * .95) - 1]}\n\n\ndef summarize(samples, threshold):\n    working = list(samples)\n    result = distribution(working)\n    result["slow"] = bool(working) and result["p95"] > threshold\n    return result\n'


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
