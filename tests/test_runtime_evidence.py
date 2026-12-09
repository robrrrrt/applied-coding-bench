from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from runtime_evidence import read_runtime_logs


class RuntimeEvidence(unittest.TestCase):
    def test_midnight_rotation_keeps_load_evidence_and_pins(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "server.log.2026-12-07").write_text("load: mmap\n")
            (root / "server.log").write_text("next day's request\n")
            (root / "unrelated.log").write_text("not this server\n")
            text, pins = read_runtime_logs(root / "server.log")
            self.assertIn("load: mmap", text)
            self.assertIn("next day's request", text)
            self.assertNotIn("not this server", text)
            self.assertEqual(set(pins), {"server.log", "server.log.2026-12-07"})
            self.assertTrue(all(len(value) == 64 for value in pins.values()))

    def test_missing_evidence_still_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(FileNotFoundError):
                read_runtime_logs(Path(directory) / "missing.log")
