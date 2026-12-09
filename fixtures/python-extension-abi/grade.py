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

def descriptor():return {'implementation':'cpython','cache_tag':'cpython-311','version':[3,11],'extension_suffix':'.cpython-311-darwin.so'}
@check('build_donor_abi_mismatch')
def mismatch():
    with tempfile.TemporaryDirectory() as d:
        base=descriptor();(Path(d)/('_ext'+base['extension_suffix'])).touch()
        for key,value in [('cache_tag','cpython-313'),('version',[3,13]),('extension_suffix','.cpython-311-aarch64-linux-gnu.so')]:
            other=dict(base);other[key]=value;raises(ValueError,lambda:m.validate(other,base,d))
@check('staged_extensions_all_match')
def staged():
    with tempfile.TemporaryDirectory() as d:
        p=Path(d);base=descriptor();(p/'nested').mkdir();(p/'nested'/('_ext'+base['extension_suffix'])).touch()
        eq(m.validate(base,base,d),None)
        (p/'_ext.cpython-313-darwin.so').touch();raises(ValueError,lambda:m.validate(base,base,d))
@check('missing_and_incomplete')
def missing():
    with tempfile.TemporaryDirectory() as d:
        base=descriptor();raises(ValueError,lambda:m.validate(base,base,d))
        (Path(d)/('_ext'+base['extension_suffix'])).touch()
        for key in base:
            other=dict(base);del other[key];raises(ValueError,lambda:m.validate(other,base,d))

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "python-extension-abi/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
