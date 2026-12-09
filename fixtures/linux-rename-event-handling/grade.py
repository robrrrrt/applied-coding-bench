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

@check('interleaved_cookies')
def interleaved():
    initial={'a':101,'b':202};r=m.RenameIndex(initial)
    r.feed([('from',11,'a',None),('from',22,'b',None),('to',11,'c',999),('to',22,'d',998)])
    eq(r.files,{'c':101,'d':202});eq(initial,{'a':101,'b':202})
@check('cross_batch_unmatched_and_flush')
def batches():
    r=m.RenameIndex({'a':1,'b':2});r.feed([('from',7,'a',None)])
    r.feed([('to',8,'incoming',3)]);eq(r.files,{'b':2,'incoming':3})
    r.feed([('to',7,'renamed',99)]);eq(r.files['renamed'],1)
    r.feed([('from',10,'b',None)]);r.flush();r.feed([('to',10,'returned',4)])
    eq(r.files,{'incoming':3,'renamed':1,'returned':4})

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "linux-rename-event-handling/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
