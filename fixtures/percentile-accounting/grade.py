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

STARTER_SYMBOLS=['distribution', 'summarize']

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
print(json.dumps({"grader_version":"percentile-accounting/1", "checks":checks,"details":details,"passed":passed}))
sys.exit(0 if passed else 1)
