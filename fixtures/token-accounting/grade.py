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

class Tokenizer:
    def __init__(self):self.calls=[]
    def encode(self,text,add_special_tokens=True):
        self.calls.append((text,add_special_tokens));return list(text)+([999] if add_special_tokens else [])
@check('trim_no_special_tokens_and_cap')
def capped():
    t=Tokenizer();eq(m.usage(t,' \nabcdefgh\n ',12,3),{'prompt':12,'completion':3,'total':15,'reasoning':3})
    eq(t.calls,[('abcdefgh',False)])
    t=Tokenizer();eq(m.usage(t,'hi',7,9)['reasoning'],2)
@check('empty_and_zero_completion')
def empty():
    for text in ['',None,' \n\t ']:
        t=Tokenizer();eq(m.usage(t,text,3,0),{'prompt':3,'completion':0,'total':3,'reasoning':0});eq(t.calls,[])
    eq(m.usage(Tokenizer(),'not empty',4,0)['reasoning'],0)

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "token-accounting/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
