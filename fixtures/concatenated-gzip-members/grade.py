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

import gzip
@check('all_members_across_chunks')
def members():
    content=gzip.compress(b'',mtime=0)+gzip.compress(b'first\n',mtime=0)+gzip.compress('🙂 end'.encode(),mtime=0)
    for width in [1,3,17,len(content)]:
        eq(m.decode_gzip([content[i:i+width] for i in range(0,len(content),width)]),b'first\n'+'🙂 end'.encode())
@check('padding_and_empty')
def padding():
    eq(m.decode_gzip([]),b'');eq(m.decode_gzip([gzip.compress(b'x',mtime=0),b'\0'*12]),b'x')
@check('checksum_truncation_and_garbage')
def corrupt():
    good=gzip.compress(b'hello',mtime=0);bad=bytearray(good);bad[-8]^=1
    for data in [bytes(bad),good[:-2],good+b'garbage']:
        raises(ValueError,lambda:m.decode_gzip([data]))

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "concatenated-gzip-members/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
