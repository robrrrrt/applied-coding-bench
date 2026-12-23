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

@check('ordinary_accumulated_64_bit_counter')
def normal():
    fd=os.eventfd(0,os.EFD_NONBLOCK|os.EFD_CLOEXEC)
    try:
        os.eventfd_write(fd,2);os.eventfd_write(fd,5);eq(m.drain_counter(fd),7);eq(m.drain_counter(fd),0)
        os.eventfd_write(fd,(1<<32)+17);eq(m.drain_counter(fd),(1<<32)+17)
    finally:os.close(fd)
@check('semaphore_drained_until_eagain')
def semaphore():
    fd=os.eventfd(0,os.EFD_NONBLOCK|os.EFD_SEMAPHORE|os.EFD_CLOEXEC)
    try:
        os.eventfd_write(fd,3);os.eventfd_write(fd,4);eq(m.drain_counter(fd),7)
        eq(m.drain_counter(fd),0);os.eventfd_write(fd,1);eq(os.eventfd_read(fd),1)
    finally:os.close(fd)
@check('unexpected_errors_propagate')
def errors():
    # Use an actual invalid descriptor at the syscall boundary. A negative
    # integer is rejected by Python's argument validation with ValueError.
    fd=os.eventfd(0,os.EFD_NONBLOCK|os.EFD_CLOEXEC)
    os.close(fd)
    raises(OSError,lambda:m.drain_counter(fd))

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "linux-eventfd/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
