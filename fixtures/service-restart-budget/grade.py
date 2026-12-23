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

@check('stable_interval_despite_frequent_ticks')
def stability():
    b=m.RestartBudget();eq(b.consume(0),1)
    for t in [5,20,40,64,65]:b.healthy(t)
    eq(b.consume(66),1)
@check('threshold_without_final_health_tick')
def boundary():
    b=m.RestartBudget();eq(b.consume(0),1);b.healthy(5);eq(b.consume(65),1)
@check('rapid_crashes_and_downtime_not_health')
def downtime():
    b=m.RestartBudget();b.healthy(0)
    eq(b.consume(1),1);eq(b.consume(1000),2);eq(b.consume(2000),3);eq(b.consume(3000),None)
    b.reset();eq(b.consume(3001),1)

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "service-restart-budget/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
