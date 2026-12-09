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

def parse(parts):
    p=m.Parser()
    for part in parts:p.feed(part)
    return p.finish()
@check('literal_tags_after_leading_block')
def literal():
    visible = "\nregex = r'<think>.*?</think>'\n<think>quoted</think>\n"
    text='<think>check\ncarefully</think>'+visible
    for width in [1,2,3,7,13,len(text)]:
        eq(parse([text[i:i+width] for i in range(0,len(text),width)]),('check\ncarefully',visible))
@check('answer_only_and_empty')
def plain():
    for text in ['', 'hello', "Example: <think>x</think>", ' <think>x</think>']:
        eq(parse(list(text)),('',text))
@check('unterminated_leading_block')
def unfinished():
    eq(parse(['<th','ink>partial'] ),('partial',''))

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "quoted-reasoning-tags/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
