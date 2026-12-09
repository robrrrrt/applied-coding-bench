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

@check('uncached_prompt_can_reclaim_hot_cache')
def uncached():eq(m.admit(1000,600,500,0,4,1100),{'credit':500,'projected':1100,'allowed':True})
@check('protect_only_cached_prefix')
def partial():
    eq(m.admit(1000,600,500,25,4,1200),{'credit':400,'projected':1200,'allowed':True})
    eq(m.admit(1000,600,500,125,4,1599),{'credit':0,'projected':1600,'allowed':False})
@check('bounds_and_large_integers')
def bounds():
    eq(m.admit(0,0,99,0,8,0),{'credit':0,'projected':0,'allowed':True})
    eq(m.admit(1<<40,1<<30,1<<30,0,16,1<<40)['projected'],1<<40)
    eq(m.admit(10,2,5,100,4,12),{'credit':0,'projected':12,'allowed':True})

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "cached-prefix-accounting/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
