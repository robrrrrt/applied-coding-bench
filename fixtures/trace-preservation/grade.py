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

@check('trace_and_all_new_metadata')
def metadata():
    from dataclasses import fields,asdict
    old=m.Output('r',delta_text='a',delta_ids=[1],text='a',tokens=1,first_token_at=1.0)
    new=m.Output('r',delta_text='bc',delta_ids=[2,3],text='abc',tokens=3,finished=True,cached=8,first_token_at=1.25,benchmark_trace=[{'width':2}],benchmark_width=4,finish_reason='stop')
    old_before=asdict(old);new_before=asdict(new);result=m.merge(old,new)
    for f in fields(new):
        expected='abc' if f.name=='delta_text' else [1,2,3] if f.name=='delta_ids' else getattr(new,f.name)
        eq(getattr(result,f.name),expected)
    eq(asdict(old),old_before);eq(asdict(new),new_before)
@check('three_queued_bursts')
def bursts():
    a=m.Output('r',delta_text='a',delta_ids=[4])
    b=m.Output('r',delta_text='b',delta_ids=[5],tokens=2)
    c=m.Output('r',delta_text='',delta_ids=[],text='ab',tokens=2,finished=True,benchmark_width=8)
    out=m.merge(m.merge(a,b),c)
    eq(out.delta_text,'ab');eq(out.delta_ids,[4,5]);eq(out.benchmark_width,8)

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "trace-preservation/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
