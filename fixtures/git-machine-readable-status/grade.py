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

@check('nul_filenames_and_rename_order')
def rename():
    data=b'R  new\nname -> x\0old name\0?? line\nbreak\0 M arrow -> literal\0'
    eq(m.parse_status(data),[{'status':'R ','path':'new\nname -> x','original':'old name'},{'status':'??','path':'line\nbreak','original':None},{'status':' M','path':'arrow -> literal','original':None}])
@check('copy_surrogateescape_and_incomplete')
def bytes_cases():
    eq(m.parse_status(b'C  dest\0src\0?? bad\xff\0'),[{'status':'C ','path':'dest','original':'src'},{'status':'??','path':'bad\udcff','original':None}])
    eq(m.parse_status(b''),[])
    for data in [b'?? no-terminator',b'R  dest\0',b'x\0']:raises(ValueError,lambda:m.parse_status(data))
@check('actual_git_machine_output')
def git():
    with tempfile.TemporaryDirectory() as d:
        def command(*args):return subprocess.check_output(['git','-C',d,*args],stderr=subprocess.DEVNULL)
        command('init','-q');(Path(d)/'new\nfile -> name').write_text('x')
        eq(m.parse_status(command('status','--porcelain=v1','-z')),[{'status':'??','path':'new\nfile -> name','original':None}])

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "git-machine-readable-status/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
