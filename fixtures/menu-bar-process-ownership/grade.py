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

def health(pid,status='healthy'):return json.dumps({'status':status,'pid':pid,'default_model':None,'engine_pool':None,'mcp':None})
@check('health_pid_not_arbitrary_listener')
def choose():
    eq(m.select_server_pid([44,81],health(81)),81)
    eq(m.select_server_pid([44,81],health(99)),None)
    eq(m.select_server_pid([],health(81)),None)
@check('fingerprint_types_and_status')
def malformed():
    for body in ['{"status":"healthy"}','null','{','[]',health(True),health(-1),health(81,'stopped')]:
        eq(m.select_server_pid([1,81],body),None)
    eq(m.select_server_pid([81],health(81,'loading')),81)
@check('actual_child_identity')
def live_child():
    child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(20)'])
    try:
        eq(m.select_server_pid([os.getpid(),child.pid],health(child.pid)),child.pid)
        eq(m.select_server_pid([os.getpid()],health(child.pid)),None)
    finally:child.terminate();child.wait(timeout=5)

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "menu-bar-process-ownership/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
