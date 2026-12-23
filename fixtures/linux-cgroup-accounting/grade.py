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

@check('unlimited_leaf_restricted_ancestor')
def hierarchy():
    with tempfile.TemporaryDirectory() as d:
        p=Path(d);leaf=p/'team'/'job';leaf.mkdir(parents=True)
        (p/'team/cpu.max').write_text('150000 100000\n');(p/'team/memory.max').write_text('4096\n')
        (leaf/'cpu.max').write_text('max 100000\n');(leaf/'memory.max').write_text('max\n')
        eq(m.effective_limits(leaf,p,8,16384),(1.5,4096))
@check('tightest_cpu_memory_and_host_caps')
def caps():
    with tempfile.TemporaryDirectory() as d:
        p=Path(d);leaf=p/'a';leaf.mkdir()
        (p/'cpu.max').write_text('40000 100000');(leaf/'cpu.max').write_text('100000 100000')
        (p/'memory.max').write_text('2000');(leaf/'memory.max').write_text('1000')
        eq(m.effective_limits(leaf,p,4,800),(.4,800))
        raises(ValueError,lambda:m.effective_limits(p.parent,p,8,8192))

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "linux-cgroup-accounting/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
