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

@check('text_only_missing_and_null_vision_config')
def text():
    for config in [{'model_type':'text'},{'model_type':'text','vision_config':None}]:
        weights={'model.layers.0.weight':[1,2]};calls=[]
        def txt(w):assert w is weights;calls.append('text');return {'layers.0.weight':w['model.layers.0.weight']}
        def vis(w):raise AssertionError('wrong sanitizer')
        eq(m.load_weights(config,weights,txt,vis),{'layers.0.weight':[1,2]});eq(calls,['text'])
        eq(weights,{'model.layers.0.weight':[1,2]})
@check('vision_export_including_empty_config')
def vision():
    for config in [{'vision_config':{}},{'vision_config':{'width':4}}]:
        calls=[]
        def txt(w):raise AssertionError('wrong sanitizer')
        def vis(w):calls.append(1);return {'vision.weight':[7]}
        eq(m.load_weights(config,{},txt,vis),{'vision.weight':[7]});eq(calls,[1])

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "text-only-model-export/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
