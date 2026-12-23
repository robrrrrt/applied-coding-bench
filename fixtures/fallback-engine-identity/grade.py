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

class Engine:
    def __init__(self,error=None):self.error=error;self.calls=[]
    def generate(self,prompt):
        self.calls.append(prompt)
        if self.error:raise self.error
        return prompt+'!',7
@check('fallback_response_and_accounting')
def fallback():
    e={'a':Engine(m.Unavailable()),'b':Engine()}
    r=m.complete('alias',{'alias':'a'},e,'b','hello')
    eq(r,{'body':{'model':'alias','text':'hello!','tokens':7,'serving_model_id':'b'},'headers':{'x-serving-model':'b'},'accounting':{'engine':'b','tokens':7}})
    eq(e['b'].calls,['hello'])
@check('alias_is_not_fallback')
def alias():
    e={'a':Engine(),'b':Engine()}
    r=m.complete('alias',{'alias':'a'},e,'b','ok')
    eq(r['body'],{'model':'alias','text':'ok!','tokens':7});eq(r['headers'],{})
    eq(r['accounting']['engine'],'a');eq(e['b'].calls,[])
@check('unrelated_and_fallback_errors_propagate')
def errors():
    raises(ValueError,lambda:m.complete('a',{}, {'a':Engine(ValueError('bad')),'b':Engine()},'b',''))
    raises(m.Unavailable,lambda:m.complete('a',{}, {'a':Engine(m.Unavailable()),'b':Engine(m.Unavailable())},'b',''))

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "fallback-engine-identity/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
