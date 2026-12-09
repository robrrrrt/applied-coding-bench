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

@check('queued_waves_do_not_inflate_rate')
def waves():
    data=[{'first':1,'end':4,'timeline':[(1,1),(2,5),(4,9)]},{'first':5,'end':8,'timeline':[(5,1),(6,5),(8,10)]}]
    eq(m.generation_rate(data),3.0)
@check('overlap_and_boundary_tokens')
def overlap():
    from copy import deepcopy
    data=[{'first':1,'end':6,'timeline':[(1,2),(3,8),(5,14),(6,18)]},{'first':3,'end':7,'timeline':[(3,3),(4,10),(7,15)]}]
    before=deepcopy(data);eq(m.generation_rate(data),5.5);eq(data,before)
@check('empty_single_and_zero_window')
def edges():
    eq(m.generation_rate([]),0.0)
    eq(m.generation_rate([{'first':2,'end':2,'timeline':[(2,1)]}]),0.0)
    eq(m.generation_rate([{'first':1,'end':3,'timeline':[(1,1),(3,9)]}]),4.0)

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "batch-throughput/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
