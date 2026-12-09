"""Exercise grading independence with real ctypes buffers and a fake SDK oracle."""
import contextlib
import ctypes
import importlib.util
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(os.environ.get("ACB_DARWIN_GRADER_SOURCE", ROOT / "fixtures/darwin-usage/grade.py"))
spec = importlib.util.spec_from_file_location("darwin_grader", SOURCE)
grader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(grader)


class IndependentDarwinChecks(unittest.TestCase):
    def grade(self, fields=3, broken_record=False):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            names = ["physical", "reads", "faults", "extra"][:fields]
            source = '''import ctypes
class Usage(ctypes.Structure):
    _fields_ = [(name,ctypes.c_uint64) for name in NAMES]
def snapshot(pid=None,query=None):
    if query is None:
        return {"footprint":123,"read_bytes":0,"pageins":0}
    RECORD_FAILURE
    usage=Usage()
    if query(pid,2,ctypes.byref(usage)) != 0: raise OSError("query failed")
    return {"footprint":usage.physical,"read_bytes":usage.reads,"pageins":usage.faults}
'''.replace("NAMES", repr(names)).replace(
                "RECORD_FAILURE", 'raise RuntimeError("broken injected record")' if broken_record else "pass")
            (root / "usage.py").write_text(source)
            (root / "test_usage.py").write_text('''import unittest
from usage import snapshot
class Smoke(unittest.TestCase):
    def test_shape(self):
        self.assertEqual(set(snapshot()),{"footprint","read_bytes","pageins"})
''')
            calls = []
            def fill(pid, flavor, out):
                calls.append((pid, flavor))
                data = struct.pack("=QQQ", 0x100001234, 0x200004321, 35)
                ctypes.memmove(out, data, len(data))
                return 0
            oracle = SimpleNamespace(usage_size=lambda:24, footprint_offset=lambda:0,
                                     read_offset=lambda:8, pageins_offset=lambda:16, fill_usage=fill)
            actual_run = subprocess.run
            def run(command, **kwargs):
                if command[0] == "xcrun": return SimpleNamespace(returncode=0)
                return actual_run(command, **kwargs)
            module = grader.load_candidate(root)
            def isolate(case, checkout, oracle_path):
                if case == "inspect": return {"allocation_size": ctypes.sizeof(module.Usage)}
                if case == "live": return module.snapshot()
                return module.snapshot(12345, fill)
            output = io.StringIO()
            with patch.object(grader.subprocess, "run", side_effect=run), patch.object(
                    grader.ctypes, "CDLL", return_value=oracle), patch.object(
                    grader, "isolated", side_effect=isolate), contextlib.redirect_stdout(output):
                status = grader.grade(root)
            return status, json.loads(output.getvalue().splitlines()[-1]), calls

    def test_valid_internal_field_renames_pass(self):
        status, result, calls = self.grade()
        self.assertEqual(status, 0)
        self.assertTrue(result["passed"])
        self.assertTrue(all(result["checks"].values()))
        self.assertEqual(calls, [(12345,2)])

    def test_larger_structure_fails_size_but_preserves_safe_checks(self):
        status, result, calls = self.grade(fields=4)
        self.assertEqual(status, 1)
        self.assertFalse(result["checks"]["usage_size"])
        for name in ("known_record","footprint_offset","read_offset","pageins_offset","live_self","starter_smoke"):
            self.assertTrue(result["checks"][name], name)
        self.assertEqual(len(calls), 1)

    def test_smaller_allocation_blocks_native_writes(self):
        status, result, calls = self.grade(fields=2)
        self.assertEqual(status, 1)
        self.assertFalse(result["checks"]["usage_size"])
        for name in grader.NATIVE_CHECKS:
            self.assertIsNone(result["checks"][name], name)
            self.assertEqual(result["details"][name]["status"], "not_run")
        self.assertEqual(calls, [])

    def test_failed_record_does_not_hide_live_and_smoke_results(self):
        status, result, calls = self.grade(broken_record=True)
        self.assertEqual(status, 1)
        self.assertFalse(result["checks"]["known_record"])
        for name in grader.FIELDS:
            self.assertIsNone(result["checks"][name], name)
        for name in ("usage_size","live_self","starter_smoke"):
            self.assertTrue(result["checks"][name], name)


class NativeCheckIsolation(unittest.TestCase):
    def test_unexpected_worker_exit_does_not_terminate_the_grader(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "usage.py").write_text("import os; os._exit(7)\n")
            with self.assertRaisesRegex(RuntimeError, "exit 7"):
                grader.isolated("inspect", root, "unused")
            (root / "usage.py").write_text("import ctypes\nclass Usage(ctypes.Structure):\n    _fields_=[('x',ctypes.c_uint64)]\ndef snapshot(): return {}\n")
            self.assertEqual(grader.isolated("inspect", root, "unused"), {"allocation_size":8})
