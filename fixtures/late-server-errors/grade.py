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

class Busy(Exception):pass
class Overloaded(Busy):pass
@check('late_error_and_mro')
def error_body():
    async def run():
        released=asyncio.Event()
        async def work():
            await released.wait();raise Overloaded('try later')
        gen=m.stream_json(work(),{Exception:lambda e:{'wrong':1},Busy:lambda e:{'error':str(e),'status':503}},.001)
        first=await asyncio.wait_for(anext(gen),1)
        assert first.isspace();released.set()
        rest=''.join([s async for s in gen]);eq(json.loads(first+rest),{'error':'try later','status':503})
    asyncio.run(run())
@check('success_and_unknown_error')
def success():
    async def run():
        async def ok():return {'answer':[1,2]}
        eq(json.loads(''.join([s async for s in m.stream_json(ok(),{})])),{'answer':[1,2]})
        async def bad():raise KeyError('unknown')
        try:[s async for s in m.stream_json(bad(),{})]
        except KeyError:pass
        else:raise AssertionError('unknown error swallowed')
    asyncio.run(run())
@check('cancellation_reaps_work')
def cancellation():
    async def run():
        started=asyncio.Event();stopped=asyncio.Event()
        async def work():
            started.set()
            try:await asyncio.Event().wait()
            finally:stopped.set()
        async def consume():return [s async for s in m.stream_json(work(),{},1)]
        task=asyncio.create_task(consume());await started.wait();task.cancel()
        try:await task
        except asyncio.CancelledError:pass
        else:raise AssertionError('cancel suppressed')
        assert stopped.is_set()
    asyncio.run(run())

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "late-server-errors/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
