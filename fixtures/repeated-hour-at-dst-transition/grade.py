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

from datetime import datetime,timezone
@check('new_york_repeated_hour')
def ny():
    eq(m.to_utc('2024-11-03T01:30:00','America/New_York',0),datetime(2024,11,3,5,30,tzinfo=timezone.utc))
    eq(m.to_utc('2024-11-03T01:30:00','America/New_York',1),datetime(2024,11,3,6,30,tzinfo=timezone.utc))
@check('other_zone_and_subsecond')
def paris():
    eq(m.to_utc('2024-10-27T02:10:11.123456','Europe/Paris',0),datetime(2024,10,27,0,10,11,123456,tzinfo=timezone.utc))
    eq(m.to_utc('2024-10-27T02:10:11.123456','Europe/Paris',1),datetime(2024,10,27,1,10,11,123456,tzinfo=timezone.utc))
@check('fold_outside_ambiguity')
def ordinary():
    for f in [0,1]:eq(m.to_utc('2024-12-02T12:00:00','America/New_York',f),datetime(2024,12,2,17,tzinfo=timezone.utc))

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "repeated-hour-at-dst-transition/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
