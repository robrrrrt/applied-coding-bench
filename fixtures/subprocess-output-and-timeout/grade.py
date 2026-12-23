import asyncio
import importlib.util
import json
import math
import os
import reprlib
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
    assert actual == expected, f"{reprlib.repr(actual)} != {reprlib.repr(expected)}"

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

@check('drain_both_pipes_beyond_capacity')
def pipes():
    script="import os;os.write(1,b'A'*262144);os.write(2,b'B'*393216)"
    r=m.capture([sys.executable,'-c',script],4)
    eq(r,{'stdout':b'A'*262144,'stderr':b'B'*393216,'returncode':0,'timed_out':False})
@check('timeout_retains_output_and_reaps_child')
def timeout():
    script="import os,time;print(os.getpid(),flush=True);os.write(2,b'before timeout');time.sleep(60)"
    r=m.capture([sys.executable,'-c',script],.5)
    assert r['timed_out'];assert r['returncode']!=0;eq(r['stderr'],b'before timeout')
    pid=int(r['stdout'].strip())
    raises(ProcessLookupError,lambda:os.kill(pid,0))
    raises(ChildProcessError,lambda:os.waitpid(pid,os.WNOHANG))
@check('normal_nonzero_exit')
def status():
    r=m.capture([sys.executable,'-c',"import sys;print('done');sys.exit(7)"],3)
    eq(r,{'stdout':b'done\n','stderr':b'','returncode':7,'timed_out':False})

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "subprocess-output-and-timeout/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
