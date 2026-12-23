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

@check('exact_record_counts')
def records():
    for value in [1,7,(1<<32)+19]:
        calls=[]
        def reader(fd,count):calls.append((fd,count));return value.to_bytes(8,sys.byteorder)
        eq(m.consume_expirations(123,reader),value);eq(calls,[(123,8)])
    raises(ValueError,lambda:m.consume_expirations(1,lambda *a:b'x'))
@check('real_periodic_timer_accumulates')
def live():
    import ctypes,time
    with tempfile.TemporaryDirectory() as d:
        p=Path(d);source=p/'timer.c';out=p/'timer.so'
        source.write_text('#include <sys/timerfd.h>\n#include <time.h>\n#include <unistd.h>\nint make_timer(void){int f=timerfd_create(CLOCK_MONOTONIC,TFD_NONBLOCK|TFD_CLOEXEC);if(f<0)return -1;struct itimerspec t={{0,10000000},{0,10000000}};if(timerfd_settime(f,0,&t,0)){close(f);return -1;}return f;}\n')
        subprocess.run(['cc','-shared','-fPIC',str(source),'-o',str(out)],check=True,capture_output=True,timeout=20)
        lib=ctypes.CDLL(str(out));fd=lib.make_timer();assert fd>=0
        try:
            time.sleep(.08);count=m.consume_expirations(fd);assert count>=2,f'expected accumulated expirations, got {count}'
        finally:os.close(fd)
@check('eagain_and_other_errors')
def errors():
    def blocked(*a):raise BlockingIOError()
    def invalid(*a):raise OSError('invalid')
    eq(m.consume_expirations(1,blocked),0);raises(OSError,lambda:m.consume_expirations(1,invalid))

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "linux-timerfd/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
