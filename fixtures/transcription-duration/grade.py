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

def clip(frames,rate,channels,width,text):
    import wave
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'audio.wav'
        with wave.open(str(p),'wb') as w:
            w.setnchannels(channels);w.setsampwidth(width);w.setframerate(rate);w.writeframes(b'\0'*(frames*channels*width))
        calls=[]
        def backend(path):calls.append(path);return {'text':text,'total_time':9.125}
        out=m.transcription(p,backend);eq(calls,[p]);eq(out,{'text':text,'duration':frames/rate})
@check('audio_duration_not_processing_time')
def duration():clip(12000,8000,1,2,'hello')
@check('rates_channels_and_empty_audio')
def formats():
    for args in [(11025,44100,2,2,'stereo'),(6000,48000,1,1,''),(0,16000,2,3,'')]:clip(*args)

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "transcription-duration/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
