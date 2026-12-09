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

@check('nested_key_value_and_metadata_ownership')
def ownership():
    batch=[{'keys':[[1,2],[3,4]],'values':[[5]],'positions':{'seen':[7]},'offset':9}]
    row=m.extract_row(batch,0);row['keys'][0][0]=99;row['values'][0].append(8);row['positions']['seen'].append(10)
    eq(batch,[{'keys':[[1,2],[3,4]],'values':[[5]],'positions':{'seen':[7]},'offset':9}])
@check('separate_extractions_and_bounds')
def multiple():
    batch=[{'keys':[[4]],'offset':0},{'keys':[[8]],'offset':2}]
    a=m.extract_row(batch,1);b=m.extract_row(batch,1);a['keys'][0][0]=3
    eq(b,{'keys':[[8]],'offset':2});eq(m.extract_row(batch,0),batch[0])
    raises(IndexError,lambda:m.extract_row(batch,5))

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "cache-row-ownership/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
