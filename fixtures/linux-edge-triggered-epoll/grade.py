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

import socket,select
@check('one_edge_drains_large_burst')
def drain():
    a,b=socket.socketpair();r=m.EdgeReader(a)
    try:
        payload=bytes(range(256))*256;b.sendall(payload)
        eq(r.read_ready(1),payload);eq(r.read_ready(.01),b'')
        b.sendall(b'next');eq(r.read_ready(1),b'next')
    finally:r.close();a.close();b.close()
@check('eof_and_socket_ownership')
def eof():
    a,b=socket.socketpair();a.settimeout(.25);r=m.EdgeReader(a)
    try:
        b.sendall(b'end');b.shutdown(socket.SHUT_WR);eq(r.read_ready(1),b'end')
    finally:r.close()
    try:assert a.fileno()>=0;eq(a.gettimeout(),.25)
    finally:a.close();b.close()
@check('edge_trigger_registration')
def flags():
    import re
    a,b=socket.socketpair();r=m.EdgeReader(a)
    try:
        masks=[]
        for path in Path('/proc/self/fdinfo').iterdir():
            try:info=path.read_text()
            except OSError:continue
            for match in re.finditer(r'tfd:\s*(\d+)\s+events:\s*([0-9a-fA-F]+)',info):
                if int(match[1])==a.fileno():masks.append(int(match[2],16))
        assert masks and any(mask&select.EPOLLET for mask in masks),masks
    finally:r.close();a.close();b.close()

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "linux-edge-triggered-epoll/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
