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

@check('build_and_relocate_native_bundle')
def relocation():
    import shutil
    with tempfile.TemporaryDirectory(prefix='bundle fixture ') as d:
        p=Path(d);original=p/'original';m.build(original)
        env={k:v for k,v in os.environ.items() if not k.startswith('DYLD_')}
        check('original_bundle_runs')(lambda:eq(subprocess.check_output([str(original/'bin/demo')],cwd='/',env=env,timeout=5).strip(),b'42'))
        moved=p/'moved bundle';shutil.move(original,moved);assert not original.exists()
        check('relocated_bundle_runs')(lambda:eq(subprocess.check_output([str(moved/'bin/demo')],cwd='/',env=env,timeout=5,stderr=subprocess.PIPE).strip(),b'42'))

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "relocated-executable-and-dylib/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
