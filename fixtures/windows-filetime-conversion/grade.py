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

def convert(ticks):return m.unix_time(ticks&0xffffffff,ticks>>32)
@check('epoch_remainders_and_negative_fraction')
def epochs():
    epoch=116444736000000000
    for offset,expected in [(0,(0,0)),(1,(0,100)),(-1,(-1,999999900)),(9999999,(0,999999900)),(-10000001,(-2,999999900))]:
        eq(convert(epoch+offset),expected)
@check('large_dates_and_epoch_origin')
def large():
    eq(convert(0),(-11644473600,0))
    eq(convert(116444736000000000+1700000000*10000000+1234567),(1700000000,123456700))
    sec,ns=convert((1<<64)-1)
    eq((sec+11644473600)*10000000+ns//100,(1<<64)-1)

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "windows-filetime-conversion/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
