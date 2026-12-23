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

@check('trust_flag_in_both_paths')
def flags():
    for stream in [False,True]:
        for trust in [False,True]:
            calls=[]
            class Tokenizer:
                def encode(self,text):eq(text,'input');return [8,9]
                def decode(self,tokens):eq(tokens,[8,9]);return 'é🙂 normalized'
            def factory(model,**kwargs):calls.append((model,kwargs));return Tokenizer()
            out=m.refine('org/model','input',trust,factory,stream)
            eq(''.join(out) if stream else out,'é🙂 normalized')
            eq(calls,[('org/model',{'trust_remote_code':trust})])
@check('factory_failure_propagates')
def error():
    def factory(*a,**kw):raise ValueError('untrusted')
    raises(ValueError,lambda:list(m.refine('m','x',False,factory,True)))

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "tokenizer-settings-in-streamed-refinement/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
