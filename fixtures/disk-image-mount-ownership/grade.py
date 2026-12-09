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

@check('real_mount_marker_ownership_and_eject')
def mounted():
    with tempfile.TemporaryDirectory(prefix='update fixture ') as d:
        p=Path(d);source=p/'payload';source.mkdir();(source/'marker.txt').write_text('independent marker')
        dmg=p/'update image.dmg'
        # A writable source image proves the candidate requested a read-only
        # mount; a compressed read-only image could conceal a missing flag.
        subprocess.run(['/usr/bin/hdiutil','create','-quiet','-srcfolder',str(source),'-format','UDRW',str(dmg)],check=True,capture_output=True,timeout=45)
        mount=None
        try:
            mount=Path(m.mount_image(dmg))
            check('owned_mount_directory')(lambda:eq(mount.resolve(),(p/'mount').resolve()))
            @check('actual_read_only_mount')
            def native_mount():
                import plistlib
                info=plistlib.loads(subprocess.check_output(
                    ['/usr/sbin/diskutil','info','-plist',str(mount)],timeout=10))
                eq(Path(info['MountPoint']).resolve(),mount.resolve())
                eq(info['WritableVolume'],False)
            check('mounted_marker_readable')(lambda:eq((mount/'marker.txt').read_text(),'independent marker'))
            m.eject_image(mount)
            check('contents_gone_after_eject')(lambda:eq((mount/'marker.txt').exists(),False))
        finally:
            if mount is not None:
                subprocess.run(['/usr/sbin/diskutil','eject','force',str(mount)],capture_output=True,timeout=15)

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "disk-image-mount-ownership/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
