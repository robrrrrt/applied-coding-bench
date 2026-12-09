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

@check('concurrent_release_once_and_wait')
def concurrent():
    async def run():
        gate=asyncio.Event();calls=[]
        async def release():calls.append(1);await gate.wait()
        r=m.Resource(release);a=asyncio.create_task(r.close());b=asyncio.create_task(r.close())
        for _ in range(5):await asyncio.sleep(0)
        eq(calls,[1]);assert not a.done() and not b.done()
        gate.set();await asyncio.gather(a,b);await r.close();eq(calls,[1])
    asyncio.run(run())
@check('cancel_one_waiter')
def cancellation():
    async def run():
        started=asyncio.Event();gate=asyncio.Event();calls=[];finished=[]
        async def release():calls.append(1);started.set();await gate.wait();finished.append(1)
        r=m.Resource(release);a=asyncio.create_task(r.close());await started.wait()
        b=asyncio.create_task(r.close());await asyncio.sleep(0);a.cancel()
        try:await a
        except asyncio.CancelledError:pass
        gate.set();await b;eq(calls,[1]);eq(finished,[1])
    asyncio.run(run())
@check('failure_retained_for_later_callers')
def failed():
    async def run():
        calls=[]
        async def release():calls.append(1);await asyncio.sleep(0);raise OSError('release failed')
        r=m.Resource(release)
        results=await asyncio.gather(r.close(),r.close(),return_exceptions=True)
        assert all(isinstance(e,OSError) for e in results)
        try:await r.close()
        except OSError:pass
        else:raise AssertionError('later caller lost failure')
        eq(calls,[1])
    asyncio.run(run())

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "concurrent-teardown/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
