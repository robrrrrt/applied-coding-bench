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


@check('incremental_generated_header_recovery')
def build():
    with tempfile.TemporaryDirectory(prefix='cmake fixture ') as d:
        out=Path(d)/'build'
        def run(*args):return subprocess.check_output(args,stderr=subprocess.STDOUT,timeout=90)
        run('cmake','-S',str(root),'-B',str(out),'-G','Ninja')
        run('cmake','--build',str(out))
        eq(run(str(out/'demo')).strip(),b'42')
        before=int((out/'generated/count').read_text())
        (out/'generated/value.h').unlink()
        check('missing_header_is_regenerated')(lambda:run('cmake','--build',str(out)))
        check('rebuilt_executable_runs')(lambda:eq(run(str(out/'demo')).strip(),b'42'))
        after=int((out/'generated/count').read_text())
        check('generator_ran_for_missing_output')(lambda:eq(after,before+1))
        run('cmake','--build',str(out))
        check('unchanged_build_does_not_regenerate')(lambda:eq(int((out/'generated/count').read_text()),after))

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "cmake-incremental-rebuild/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
