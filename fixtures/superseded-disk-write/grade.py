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

@check('newer_write_survives_late_old_completion')
def out_of_order():
    async def run(d):
        s=m.DiskStore(d);old=asyncio.Event();new=asyncio.Event()
        a=s.submit('key',b'old',old);b=s.submit('key',b'new',new)
        new.set();await b;eq(s.read('key'),b'new')
        old.set();await a;eq(s.read('key'),b'new');eq(sorted(p.name for p in Path(d).iterdir()),['key'])
    with tempfile.TemporaryDirectory() as d:asyncio.run(run(d))
@check('keys_independent_and_empty_bytes')
def independent():
    async def run(d):
        s=m.DiskStore(d);gate=asyncio.Event()
        a=s.submit('A',b'',gate);b=s.submit('B',b'value',gate);eq(s.read('A'),None)
        gate.set();await asyncio.gather(a,b);eq(s.read('A'),b'');eq(s.read('B'),b'value')
    with tempfile.TemporaryDirectory() as d:asyncio.run(run(d))

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "superseded-disk-write/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
