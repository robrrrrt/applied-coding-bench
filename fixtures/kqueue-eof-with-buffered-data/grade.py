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

import socket
@check('eof_with_buffered_bytes')
def buffered():
    for payload in [b'hello',bytes(range(256))*128,b'']:
        a,b=socket.socketpair()
        try:
            # Enqueue the complete burst before invoking the reader, including
            # on Darwin guests whose default local-socket buffers are smaller.
            a.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,131072)
            b.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,131072)
            b.sendall(payload);b.shutdown(socket.SHUT_WR)
            eq(m.read_to_eof(a,2),payload);assert a.fileno()>=0;eq(a.gettimeout(),None)
        finally:a.close();b.close()
@check('timeout_restores_socket_mode')
def timeout():
    a,b=socket.socketpair();a.settimeout(.75)
    try:raises(TimeoutError,lambda:m.read_to_eof(a,.03));eq(a.gettimeout(),.75)
    finally:a.close();b.close()

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "kqueue-eof-with-buffered-data/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
