"""Grade Darwin snapshots independently of private ctypes member names."""
import ctypes
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile

VERSION = "darwin-usage/2"
FIELDS = {"footprint_offset": ("footprint", 0x100001234),
          "read_offset": ("read_bytes", 0x200004321),
          "pageins_offset": ("pageins", 35)}
NATIVE_CHECKS = (*FIELDS, "known_record", "live_self", "starter_smoke")


def load_candidate(checkout):
    checkout = Path(checkout).resolve()
    sys.path.insert(0, str(checkout))
    spec = importlib.util.spec_from_file_location("usage", checkout / "usage.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def child_check(case, checkout, oracle_path):
    module = load_candidate(checkout)
    if case == "inspect":
        if not callable(module.snapshot): raise TypeError("snapshot must be callable")
        return {"allocation_size": ctypes.sizeof(module.Usage)}
    if case == "live": return module.snapshot()
    oracle = ctypes.CDLL(str(oracle_path))
    oracle.fill_usage.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
    oracle.fill_usage.restype = ctypes.c_int
    return module.snapshot(12345, oracle.fill_usage)


def isolated(case, checkout, oracle_path, seconds=10):
    """Use a fresh interpreter so native faults and imported thread state stay isolated."""
    command = [sys.executable, str(Path(__file__).resolve()), "--child", case,
               str(checkout), str(oracle_path)]
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               start_new_session=True)
    try:
        try:
            output, error = process.communicate(timeout=seconds)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.communicate()
            raise TimeoutError("Native check exceeded its deadline") from None
        try:
            reply = json.loads(output.decode(errors="replace").splitlines()[-1])
        except (ValueError, IndexError):
            diagnostic = error.decode(errors="replace")[-4000:]
            raise RuntimeError(f"Native check exited without a result (exit {process.returncode}): {diagnostic}") from None
        if process.returncode != 0 or not reply.get("ok"):
            raise RuntimeError(reply.get("error", f"Native check exited {process.returncode}"))
        return reply["value"]
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.communicate()


def grade(checkout):
    checkout = Path(checkout).resolve()
    checks, details, observed = {}, {}, {}

    def blocked(name, reason):
        checks[name] = None
        details[name] = {"status": "not_run", "reason": reason}

    def check(name, operation, seconds=30):
        def expired(signum, frame):
            raise TimeoutError(f"check exceeded {seconds} seconds")
        previous_handler = signal.signal(signal.SIGALRM, expired)
        previous_timer = signal.setitimer(signal.ITIMER_REAL, seconds)
        try:
            operation()
            checks[name] = True
        except Exception as error:
            checks[name] = False
            message = type(error).__name__ + ": " + str(error)
            if isinstance(error, subprocess.CalledProcessError):
                extra = error.stderr or error.stdout or b""
                if isinstance(extra, bytes): extra = extra.decode(errors="replace")
                if extra: message += "\n" + extra[-4000:]
            details[name] = {"status": "fail", "reason": message[-4000:]}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, previous_handler)
            if previous_timer[0]: signal.setitimer(signal.ITIMER_REAL, *previous_timer)

    def expect(actual, expected):
        if actual != expected:
            raise AssertionError(f"{actual!r} != {expected!r}")

    def finish():
        passed = bool(checks) and all(value is True for value in checks.values())
        print(json.dumps({"grader_version": VERSION, "checks": checks, "details": details,
                          "native": observed.get("native", {}), "passed": passed}))
        return int(not passed)

    def inspect_candidate():
        observed.update(isolated("inspect", checkout, "unused"))
    check("candidate_import", inspect_candidate)

    with tempfile.TemporaryDirectory() as build:
        def build_oracle():
            dylib = Path(build) / "oracle.dylib"
            subprocess.run(["xcrun", "--sdk", "macosx", "clang", "-dynamiclib", "-Wall", "-Werror",
                            Path(__file__).with_name("oracle.c"), "-o", dylib],
                           check=True, capture_output=True, timeout=90)
            oracle = ctypes.CDLL(str(dylib))
            native = {}
            for name in ("usage_size", *FIELDS):
                function = getattr(oracle, name)
                function.restype = ctypes.c_size_t
                native[name] = function()
            oracle.fill_usage.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
            oracle.fill_usage.restype = ctypes.c_int
            observed.update(oracle_path=dylib, native=native)
        check("oracle_build", build_oracle, seconds=120)

        if not checks["candidate_import"] or not checks["oracle_build"]:
            for name in ("usage_size", *NATIVE_CHECKS):
                blocked(name, "Candidate import and the native oracle are required.")
            return finish()

        actual_size = observed["allocation_size"]
        expected_size = observed["native"]["usage_size"]
        check("usage_size", lambda: expect(actual_size, expected_size))
        if actual_size < expected_size:
            for name in NATIVE_CHECKS:
                blocked(name, f"Allocation is {actual_size} bytes; native calls require {expected_size}.")
            return finish()

        # A larger allocation is safe to inspect, although it still fails the
        # version-2 size contract. Never write a native record into a smaller one.
        def known_record():
            record = isolated("record", checkout, observed["oracle_path"])
            observed["record"] = record
            expect(record, {key: value for key, value in FIELDS.values()})
        check("known_record", known_record)
        for name, (key, expected) in FIELDS.items():
            if "record" not in observed:
                blocked(name, "The injected snapshot did not return a record.")
            else:
                # The SDK creates the native record. Reading its distinct
                # sentinel values verifies mapping without requiring private
                # ctypes fields to retain the starter's spelling.
                check(name, lambda key=key, expected=expected: expect(observed["record"][key], expected))

        def live_self():
            live = isolated("live", checkout, observed["oracle_path"])
            expect(set(live), {"footprint", "read_bytes", "pageins"})
            if not (live["footprint"] > 0 and live["read_bytes"] >= 0 and live["pageins"] >= 0):
                raise AssertionError("Invalid live process counters")
        check("live_self", live_self)
        check("starter_smoke", lambda: subprocess.run(
            [sys.executable, "-m", "unittest", "test_usage"], cwd=checkout,
            check=True, capture_output=True, timeout=25))
    return finish()


if __name__ == "__main__":
    if sys.argv[1] == "--child":
        try:
            value = child_check(sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4]))
            print(json.dumps({"ok": True, "value": value}))
        except BaseException as error:
            print(json.dumps({"ok": False, "error": type(error).__name__ + ": " + str(error)}))
            sys.exit(1)
    else:
        sys.exit(grade(Path(sys.argv[1])))
