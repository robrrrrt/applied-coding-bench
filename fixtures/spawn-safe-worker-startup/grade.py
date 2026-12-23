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


@check('import_is_inert')
def importing():
    probe="""import importlib.util,multiprocessing,sys
class Context:
    def Pool(self,*a,**k): raise RuntimeError('pool started during import')
multiprocessing.get_context=lambda *a,**k: Context()
s=importlib.util.spec_from_file_location('candidate',sys.argv[1]);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
print('inert')
"""
    eq(subprocess.check_output([sys.executable,'-c',probe,str(root/'solution.py')],timeout=5,stderr=subprocess.PIPE).strip(),b'inert')
def actual():
    import signal
    process=subprocess.Popen([sys.executable,str(root/'solution.py'),'[3,-4,0,8]'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
    try:
        out,err=process.communicate(timeout=15);eq(process.returncode,0)
        rows=json.loads(out);eq([r[0] for r in rows],[9,16,0,64]);assert all(type(r[1]) is int and r[1] not in [os.getpid(),process.pid] for r in rows)
    finally:
        if process.poll() is None:os.killpg(process.pid,signal.SIGKILL);process.communicate()

if checks['import_is_inert']:
    check('actual_spawn_workers_and_order')(actual)
else:
    checks['actual_spawn_workers_and_order']=None
    details['actual_spawn_workers_and_order']='Not run: importing the starter would recursively start workers.'

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "spawn-safe-worker-startup/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
