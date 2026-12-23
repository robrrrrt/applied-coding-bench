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

@check('nested_reconciliation_and_prefix_boundary')
def tree():
    with tempfile.TemporaryDirectory() as d:
        p=Path(d);(p/'a/nested').mkdir(parents=True);(p/'ab').mkdir()
        (p/'a/nested/new').write_text('new');(p/'a/changed').write_text('fresh');(p/'ab/keep').write_text('not scanned')
        old={'a/gone':'old','a/changed':'stale','ab/keep':'saved'}
        eq(m.apply_event(p,old,'a',1|0x100),{'a/nested/new':'new','a/changed':'fresh','ab/keep':'saved'})
        eq(old,{'a/gone':'old','a/changed':'stale','ab/keep':'saved'})
@check('deleted_subtree_and_symlinks')
def deleted():
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as outside:
        p=Path(d);(p/'a').mkdir();(Path(outside)/'secret').write_text('outside')
        (p/'a/link').symlink_to(Path(outside)/'secret')
        eq(m.apply_event(p,{'a/link':'old','b':'keep'},'a',1),{'b':'keep'})
        eq(m.apply_event(p,{'gone/x':'old','gone2/x':'keep'},'gone',1),{'gone2/x':'keep'})
@check('ordinary_file_event')
def file():
    with tempfile.TemporaryDirectory() as d:
        p=Path(d);(p/'x').write_text('current')
        eq(m.apply_event(p,{'y':'keep'},'x',0),{'x':'current','y':'keep'})

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "fsevents-subtree-rescan/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
