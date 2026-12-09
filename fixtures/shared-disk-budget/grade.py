import asyncio
import importlib.util
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import signal
import time
import tempfile

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
checks, details = {}, {}
def check(name):
    def run(fn):
        if m is None:
            checks[name] = None
            details[name] = "Not run: the candidate module could not be imported."
            return fn
        def expired(signum, frame):
            raise TimeoutError("independent check exceeded 20 seconds")
        previous_handler=signal.signal(signal.SIGALRM,expired)
        previous_timer=signal.setitimer(signal.ITIMER_REAL,20)
        started=time.monotonic()
        try:
            fn()
            checks[name] = True
        except Exception as error:
            checks[name] = False
            details[name] = type(error).__name__ + ": " + str(error)
        finally:
            signal.setitimer(signal.ITIMER_REAL,0)
            signal.signal(signal.SIGALRM,previous_handler)
            if previous_timer[0]:
                signal.setitimer(signal.ITIMER_REAL,max(.001,previous_timer[0]-(time.monotonic()-started)),previous_timer[1])
        return fn
    return run

def eq(actual, expected):
    assert actual == expected, f"{actual!r} != {expected!r}"

def raises(kind, fn):
    try:
        fn()
    except kind:
        return
    raise AssertionError(f"expected {kind.__name__}")

try:
    spec = importlib.util.spec_from_file_location("candidate_solution", root / "solution.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    checks["import"] = True
except Exception as error:
    m = None
    checks["import"] = False
    details["import"] = type(error).__name__ + ": " + str(error)

@check('global_budget_and_cross_model_lru')
def shared():
    with tempfile.TemporaryDirectory() as d:
        c=m.Cache(d,8);assert c.put('A','x',b'aaa');assert c.put('B','x',b'bbb')
        eq(c.get('A','x'),b'aaa');assert c.put('C','x',b'cccc')
        eq(c.get('B','x'),None);eq(c.get('A','x'),b'aaa');eq(c.get('C','x'),b'cccc')
        eq(sum(p.stat().st_size for p in Path(d).iterdir()),7)
@check('replacement_oversize_and_zero')
def replacement():
    with tempfile.TemporaryDirectory() as d:
        c=m.Cache(d,5);assert c.put('A','x',b'1234');assert c.put('A','x',b'1')
        assert c.put('B','x',b'2345');eq(c.put('A','x',b'123456'),False)
        eq(c.get('A','x'),b'1');eq(c.get('B','x'),b'2345')
        assert c.put('C','empty',b'');eq(c.get('C','empty'),b'')
        eq(sum(p.stat().st_size for p in Path(d).iterdir()),5)

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "shared-disk-budget/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
