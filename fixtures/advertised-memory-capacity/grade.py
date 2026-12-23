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

@check('advertised_capacity')
def capacities():
    for n in [8,24,36,48,64,128,192]:
        eq(m.memory_label(n*(1<<30)),f'{n}.0 GB');eq(m.memory_label(n*(1<<30),True),f'{n} GB')
@check('rounding_and_separate_disk_units')
def rounding():
    eq(m.memory_label(2684354560),'2.5 GB');eq(m.memory_label(2684354560,True),'3 GB')
    eq(m.memory_label(0),'0.0 GB');eq(m.disk_label(512000000000),'512.0 GB')

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "advertised-memory-capacity/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
