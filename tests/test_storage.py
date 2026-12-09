import fcntl
import io
import json
import os
from contextlib import redirect_stdout
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import guest_diagnostics
import storage


def runtime(root, pid=999999999):
    folder = root / "runtime/m/1"
    (folder / "cache/blocks").mkdir(parents=True)
    (folder / "cache/blocks/a").write_bytes(b"x" * 1000)
    (folder / "logs").mkdir()
    (folder / "logs/server.log").write_text("log")
    (folder / storage.MARKER).write_text(json.dumps({"kind": "omlx-runtime", "pid": pid}))
    return folder


class Storage(unittest.TestCase):
    def run_cli(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            storage.main([*args, "--no-guests"])
        return out.getvalue()

    def test_preview_deletes_nothing_and_apply_removes_only_the_cache(self):
        with tempfile.TemporaryDirectory() as d:
            folder = runtime(Path(d))
            self.assertIn("would delete", self.run_cli("--results", d))
            self.assertTrue((folder / "cache").exists())
            self.run_cli("--results", d, "--apply")
            self.assertFalse((folder / "cache").exists())
            self.assertEqual((folder / "logs/server.log").read_text(), "log")
            self.assertEqual(json.loads((folder / "cache-removed.json").read_text())["bytes"], 1000)

    def test_unmarked_folders_and_active_runs_are_refused(self):
        with tempfile.TemporaryDirectory() as d:
            plain = Path(d) / "other/cache"
            plain.mkdir(parents=True)
            with self.assertRaisesRegex(ValueError, "not created by the bench"):
                storage.remove_cache(plain.parent)
            live = runtime(Path(d), pid=os.getpid())
            self.assertIn("still active", self.run_cli("--results", d, "--apply"))
            self.assertTrue((live / "cache").exists())
            self.assertTrue(plain.exists())

    def test_locked_results_folder_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            folder = runtime(Path(d))
            with (Path(d) / ".lock").open("w") as lease:
                fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.assertIn("locked", self.run_cli("--results", d, "--apply"))
            self.assertTrue((folder / "cache").exists())

    def test_failed_guest_is_deleted_after_diagnostics_unless_kept(self):
        name = "acb-" + "0" * 32
        with tempfile.TemporaryDirectory() as d:
            attempt = Path(d) / "author"
            attempt.mkdir()
            (attempt / "vm-name").write_text(name)
            (attempt / "worker-error.log").write_text("lost")
            with patch.object(guest_diagnostics, "REGISTRY", Path(d) / "registry"), \
                 patch.object(guest_diagnostics, "probe", return_value="ok"):
                for keep, suppressed in (("1", True), ("", False)):
                    guest_diagnostics.register(attempt)
                    with patch.dict(os.environ, {guest_diagnostics.KEEP_ENV: keep}):
                        self.assertEqual(guest_diagnostics.before_cleanup("tart", "delete", name), suppressed)
                    self.assertTrue((attempt / "diagnostics/incident.json").exists())
                    (attempt / "diagnostics/incident.json").unlink()
                self.assertFalse((Path(d) / "registry" / name).exists())


if __name__ == "__main__":
    unittest.main()
