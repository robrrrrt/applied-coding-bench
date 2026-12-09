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

import struct
def pack(records):
    out=b''
    for i,(action,name,padding) in enumerate(records):
        data=name.encode('utf-16-le');size=(12+len(data)+3)//4*4+padding
        out+=struct.pack('<III',size if i+1<len(records) else 0,action,len(data))+data+b'\0'*(size-12-len(data))
    return out
@check('byte_length_padding_and_record_offsets')
def records():
    rows=[(4,'old🙂.txt',8),(5,'new name.txt',0),(3,'漢字',4)]
    eq(m.decode_notifications(pack(rows)),[(a,n) for a,n,_ in rows])
@check('single_and_empty')
def single():
    eq(m.decode_notifications(b''),[]);eq(m.decode_notifications(pack([(1,'x',8)])),[(1,'x')])
@check('malformed_records_rejected')
def malformed():
    bad=[b'x',struct.pack('<III',0,1,3)+b'abc',struct.pack('<III',0,1,8)+b'xy',
         struct.pack('<III',4,1,2)+b'x\0'+b'\0'*20,struct.pack('<III',99,1,2)+b'x\0',
         struct.pack('<III',0,1,2)+b'\x00\xd8']
    for data in bad:raises(ValueError,lambda:m.decode_notifications(data))

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "windows-notification-parser/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
