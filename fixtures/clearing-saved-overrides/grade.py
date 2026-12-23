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

@check('clear_reload_and_defaults')
def clear():
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'settings.json';defaults={'alias':'base','type':'text','limit':32}
        m.save_patch(p,'A',{'alias':'custom','type':'vision','limit':48})
        m.save_patch(p,'A',{'alias':None,'type':None})
        eq(m.effective(p,'A',defaults),{'alias':'base','type':'text','limit':48})
        eq(defaults,{'alias':'base','type':'text','limit':32})
@check('missing_and_falsy_values_preserved')
def preserve():
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'settings.json'
        m.save_patch(p,'B',{'unrelated':[1,2]})
        m.save_patch(p,'A',{'alias':'','enabled':False,'limit':0})
        m.save_patch(p,'A',{})
        eq(m.effective(p,'A',{}),{'alias':'','enabled':False,'limit':0})
        eq(m.effective(p,'B',{}),{'unrelated':[1,2]})
        m.save_patch(p,'A',{'absent':None})
        assert 'absent' not in m.effective(p,'A',{})

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "clearing-saved-overrides/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
