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

@check('home_expansion_and_local_loading')
def local():
    with tempfile.TemporaryDirectory(prefix='draft home ') as d:
        home=Path(d); p=home/'models'/'draft with spaces';p.mkdir(parents=True)
        (p/'config.json').write_text('{"draft":true}')
        eq(m.configured_path('~/models/draft with spaces',d),str(p))
        eq(m.find_draft(['~/absent','~/models/draft with spaces'],d),str(p))
        eq(m.configured_path('~',d),d)
@check('remote_ids_and_candidate_order')
def remote():
    for value in [None,'org/name','/absolute/model','~someone/model']:
        eq(m.configured_path(value,'/fake/home'),value)
    with tempfile.TemporaryDirectory() as d:
        a=Path(d)/'a';b=Path(d)/'b';a.mkdir();b.mkdir()
        (a/'config.json').write_text('{"draft":false}');(b/'config.json').write_text('{"draft":true}')
        eq(m.find_draft([str(a),str(b)],d),str(b))
        eq(m.find_draft([str(a)],d),None)
        (a/'config.json').write_text('[]');eq(m.find_draft([str(a),str(b)],d),str(b))

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "user-relative-model-path/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
