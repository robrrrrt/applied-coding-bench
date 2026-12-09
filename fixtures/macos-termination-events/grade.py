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


@check('native_apple_event_reasons')
def events():
    with tempfile.TemporaryDirectory() as d:
        p=Path(d);main=p/'main.swift'
        main.write_text("""
import AppKit
import Carbon
func event(_ reason: OSType?, parameter: Bool = false, cls: AEEventClass = AEEventClass(kCoreEventClass), id: AEEventID = AEEventID(kAEQuitApplication)) -> NSAppleEventDescriptor {
    let e = NSAppleEventDescriptor(eventClass: cls, eventID: id, targetDescriptor: nil, returnID: AEReturnID(kAutoGenerateReturnID), transactionID: AETransactionID(kAnyTransactionID))
    if let r = reason {
        let d = NSAppleEventDescriptor(typeCode: r)
        if parameter { e.setParam(d, forKeyword: AEKeyword(kAEQuitReason)) }
        else { e.setAttribute(d, forKeyword: AEKeyword(kAEQuitReason)) }
    }
    return e
}
var out: [String: Bool] = [:]
out["ordinary_quit_cancelled"] = !QuitPolicy.shouldTerminate(explicit: false, event: event(nil))
out["missing_event_cancelled"] = !QuitPolicy.shouldTerminate(explicit: false, event: nil)
out["explicit_quit_allowed"] = QuitPolicy.shouldTerminate(explicit: true, event: nil)
for reason in [OSType(kAEQuitAll), OSType(kAEShutDown), OSType(kAERestart), OSType(kAEReallyLogOut)] {
    for parameter in [false, true] {
        out["system_\\(reason)_parameter_\\(parameter)"] = QuitPolicy.shouldTerminate(explicit: false, event: event(reason, parameter: parameter))
    }
}
out["wrong_class_rejected"] = !QuitPolicy.shouldTerminate(explicit: false, event: event(OSType(kAEShutDown), cls: 0))
out["wrong_id_rejected"] = !QuitPolicy.shouldTerminate(explicit: false, event: event(OSType(kAEShutDown), id: 0))
out["unknown_reason_rejected"] = !QuitPolicy.shouldTerminate(explicit: false, event: event(0))
print(String(data: try! JSONSerialization.data(withJSONObject: out, options: [.sortedKeys]), encoding: .utf8)!)
""")
        exe=p/'events'
        subprocess.run(['xcrun','swiftc',str(root/'Solution.swift'),str(main),'-o',str(exe)],check=True,capture_output=True,timeout=90)
        results=json.loads(subprocess.check_output([str(exe)],timeout=10))
        for name,passed in results.items():checks[name]=passed

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "macos-termination-events/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
