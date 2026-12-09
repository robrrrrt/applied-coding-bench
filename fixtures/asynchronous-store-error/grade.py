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

@check('propagates_failure_after_all_snapshot_writes_settle')
def failures():
    async def run():
        q=m.StoreQueue();done=[];gate=asyncio.Event()
        async def fail():raise OSError('first failure')
        async def success():await gate.wait();done.append('saved')
        q.submit(fail());q.submit(success());d=asyncio.create_task(q.drain())
        for _ in range(4):await asyncio.sleep(0)
        assert not d.done();gate.set()
        try:await d
        except OSError as e:eq(str(e),'first failure')
        else:raise AssertionError('store error swallowed')
        eq(done,['saved']);await q.drain()
    asyncio.run(run())
@check('new_tasks_remain_for_next_boundary')
def later():
    async def run():
        q=m.StoreQueue();gate=asyncio.Event();second=asyncio.Event()
        async def wait(g):await g.wait()
        q.submit(wait(gate));d=asyncio.create_task(q.drain());await asyncio.sleep(0)
        next_task=q.submit(wait(second));gate.set();await d;assert not next_task.done()
        d2=asyncio.create_task(q.drain());await asyncio.sleep(0);assert not d2.done()
        second.set();await d2;assert next_task.done()
    asyncio.run(run())

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "asynchronous-store-error/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
