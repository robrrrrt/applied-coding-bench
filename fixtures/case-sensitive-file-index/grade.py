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
            raise TimeoutError("independent check exceeded 120 seconds")
        previous_handler=signal.signal(signal.SIGALRM,expired)
        previous_timer=signal.setitimer(signal.ITIMER_REAL,120)
        started=time.monotonic()
        try:
            fn()
            checks[name] = True
        except Exception as error:
            checks[name] = False
            details[name] = type(error).__name__ + ": " + str(error)
            if isinstance(error, subprocess.CalledProcessError):
                diagnostic = error.stderr or error.stdout or b""
                if isinstance(diagnostic, bytes): diagnostic = diagnostic.decode(errors="replace")
                if diagnostic: details[name] += "\n" + diagnostic[-4000:]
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

@check('case_sensitive_apfs_file_identity')
def volume():
    with tempfile.TemporaryDirectory() as d:
        p=Path(d);image=p/'case.dmg';mount=p/'mount';mount.mkdir()
        subprocess.run(['/usr/bin/hdiutil','create','-quiet','-size','512m','-fs','Case-sensitive APFS','-volname','ACBCase',str(image)],check=True,capture_output=True,timeout=45)
        attached=False
        try:
            subprocess.run(['/usr/sbin/diskutil','image','attach','--nobrowse','--mountPoint',str(mount),str(image)],check=True,capture_output=True,timeout=30);attached=True
            work=mount/'fixture';work.mkdir()
            (work/'Readme').write_bytes(b'first');(work/'README').write_bytes(b'second')
            assert (work/'Readme').read_bytes()==b'first' and (work/'README').read_bytes()==b'second','test volume is not case sensitive'
            (work/'Sub').mkdir();(work/'Sub/a').write_bytes(b'a');(work/'Sub/A').write_bytes(b'A')
            (work/'link').symlink_to(work/'Readme')
            eq(m.index_files(work),{'Readme':b'first','README':b'second','Sub/a':b'a','Sub/A':b'A'})
        finally:
            if attached:subprocess.run(['/usr/sbin/diskutil','eject','force',str(mount)],capture_output=True,timeout=20)

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "case-sensitive-file-index/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
