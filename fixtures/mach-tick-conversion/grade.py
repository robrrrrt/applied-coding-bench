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
def check(name, requires=None):
    def run(fn):
        if requires is not None and checks.get(requires) is not True:
            checks[name] = None
            details[name] = "Not run: required check failed: " + requires
            return fn
        def expired(signum, frame):
            raise TimeoutError("independent check exceeded 120 seconds")
        previous_handler=signal.signal(signal.SIGALRM,expired)
        previous_timer=signal.setitimer(signal.ITIMER_REAL,120)
        started=time.monotonic()
        try:
            fn()
            checks[name] = True
        except Exception as error:
            checks[name] = False
            details[name] = type(error).__name__ + ": " + str(error)
            if isinstance(error, subprocess.CalledProcessError):
                diagnostic = error.stderr or error.stdout or b""
                if isinstance(diagnostic, bytes): diagnostic = diagnostic.decode(errors="replace")
                if diagnostic: details[name] += "\n" + diagnostic[-4000:]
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


import ctypes
build=tempfile.TemporaryDirectory()
library=None
@check('compile')
def compile_code():
    output=Path(build.name)/('code.dylib' if sys.platform=='darwin' else 'code.so')
    flags=['-dynamiclib'] if sys.platform=='darwin' else ['-shared','-fPIC']
    subprocess.run(['cc','-std=c11','-O2','-Wall','-Werror',*flags,str(root/'solution.c'),'-o',str(output)],check=True,capture_output=True,timeout=30)
    global library
    library=ctypes.CDLL(str(output))
@check('wide_intermediate_and_exact_floor', requires='compile')
def wide():
    f=library.ticks_to_ns;f.argtypes=[ctypes.c_uint64,ctypes.c_uint32,ctypes.c_uint32];f.restype=ctypes.c_uint64
    for t,n,d in [(1<<60,125,1000),((1<<64)-1,7,7),((1<<63)+91,3,5),(123456789012345,1000000001,1000000003)]:
        eq(f(t,n,d),t*n//d)
@check('unit_timebase_zero_and_remainders', requires='compile')
def small():
    for t,n,d in [(0,125,3),(1,1,1),(7,125,3),(99,1,8)]:eq(library.ticks_to_ns(t,n,d),t*n//d)

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "mach-tick-conversion/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
