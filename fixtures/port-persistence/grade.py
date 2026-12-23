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

def free_port():
    import socket
    with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]
def responds(port):
    import urllib.request
    with urllib.request.urlopen(f'http://127.0.0.1:{port}',timeout=2) as r:eq(r.read(),b'ok')
@check('live_change_and_new_instance_use_saved_port')
def restart():
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'settings.json';p.write_text(json.dumps({'port':free_port(),'models':['keep'],'cache':{'limit':42}}))
        s=m.Service(p)
        try:
            old=s.start();responds(old);new=free_port();assert new!=old
            eq(s.change_port(new),new);responds(new);s.stop()
            other=m.Service(p)
            try:eq(other.start(),new);responds(new)
            finally:other.stop()
            eq(json.loads(p.read_text()),{'port':new,'models':['keep'],'cache':{'limit':42}})
        finally:s.stop()
@check('offline_change_does_not_start_service')
def offline():
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'settings.json';p.write_text('{"port":0,"keep":true}')
        s=m.Service(p);port=free_port();eq(s.change_port(port),None);eq(s.server,None)
        try:eq(s.start(),port)
        finally:s.stop()

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "port-persistence/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
