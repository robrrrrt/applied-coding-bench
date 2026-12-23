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

def state(s):return s.running,s.model,s.bench
@check('cancel_then_idle_clears_previous_state')
def idle():
    s=m.Status();assert s.apply('{"running":true,"current_model":"m","current_bench_id":"b"}')
    assert s.apply('{"running":false,"current_model":null,"current_bench_id":null,"queue":[]}')
    eq(state(s),(False,None,None))
@check('invalid_response_is_atomic')
def invalid():
    s=m.Status();assert s.apply('{"running":true,"current_model":"m","current_bench_id":"b"}')
    for p in ['{}','null','{','{"running":true,"current_model":null,"current_bench_id":"b"}','{"running":true,"current_model":"","current_bench_id":"b"}','{"running":0,"current_model":null,"current_bench_id":null}']:
        eq(s.apply(p),False);eq(state(s),(True,'m','b'))
@check('new_run_after_cancel')
def restart():
    s=m.Status();assert s.apply('{"running":false,"current_model":null,"current_bench_id":null}')
    assert s.apply('{"running":true,"current_model":"next","current_bench_id":"new"}');eq(state(s),(True,'next','new'))

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "cancellation-polling/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
