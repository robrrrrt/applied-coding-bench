"""Exercise the actual Tart adapter against a fake executable, without booting a VM."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import uuid


TOOLS = Path(__file__).resolve().parents[1] / "tools"


class GuestDiagnostics(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.name = "acb-" + uuid.uuid4().hex
        self.calls = self.root / "calls"
        self.bin = self.root / "bin"
        self.bin.mkdir()
        for command in ("tart", "vm_stat", "sysctl", "log"):
            path = self.bin / command
            path.write_text('#!/bin/sh\necho "${0##*/} $1" >> "$CALLS"\n'
                            'if [ "$1" = exec ]; then echo "transport unavailable" >&2; exit 14; fi\n')
            path.chmod(0o755)
        self.env = dict(os.environ, CALLS=str(self.calls), PATH=str(self.bin) + ":" + os.environ["PATH"],
                        PYTHONDONTWRITEBYTECODE="1", ACB_KEEP_FAILED_GUESTS="1")
        self.directory = self.root / "author"
        self.addCleanup((TOOLS.parent / "runs/.diagnostic-guests" / self.name).unlink, missing_ok=True)

    def adapter(self, action, **kwargs):
        subprocess.run([sys.executable, str(TOOLS / "tart_author"), action, self.name],
                       env=self.env, check=True, stderr=subprocess.PIPE, **kwargs)

    def boot(self):
        self.directory.mkdir()
        (self.directory / "vm-name").write_text(self.name)
        with (self.directory / "boot.log").open("wb") as log:
            self.adapter("run", stdout=log)

    def test_disconnect_collects_before_stop_and_retains_disk(self):
        self.boot()
        (self.directory / "worker-error.log").write_text("Transport became inactive")
        self.adapter("stop")
        self.adapter("delete")
        self.adapter("delete")
        calls = self.calls.read_text().splitlines()
        self.assertLess(calls.index("tart exec"), calls.index("tart stop"))
        self.assertNotIn("tart delete", calls)
        incident = json.loads((self.directory / "diagnostics/incident.json").read_text())
        self.assertEqual(incident["guest"], self.name)
        self.assertEqual(incident["probes"]["guest"], "14")

    def test_default_deletes_failed_guest_after_diagnostics(self):
        self.env["ACB_KEEP_FAILED_GUESTS"] = ""
        self.boot()
        (self.directory / "worker-error.log").write_text("Transport became inactive")
        self.adapter("delete")
        calls = self.calls.read_text().splitlines()
        self.assertLess(calls.index("tart exec"), calls.index("tart delete"))
        incident = json.loads((self.directory / "diagnostics/incident.json").read_text())
        self.assertEqual(incident["disposition"], "delete guest after diagnostics")

    def test_delete_after_early_exit_also_preserves_disk(self):
        self.boot()
        self.adapter("delete")
        incident = json.loads((self.directory / "diagnostics/incident.json").read_text())
        self.assertEqual(incident["first_cleanup_action"], "delete")
        self.assertNotIn("tart delete", self.calls.read_text())

    def test_captured_empty_patch_uses_normal_cleanup(self):
        self.boot()
        for f in ("submission.patch", "transcript.jsonl", "cli.stderr"):
            (self.directory / f).touch()
        self.adapter("stop")
        self.adapter("delete")
        self.assertEqual(self.calls.read_text().splitlines(), ["tart run", "tart stop", "tart delete"])
        self.assertFalse((self.directory / "diagnostics").exists())

    def test_infrastructure_failure_during_grading_preserves_disk(self):
        self.directory = self.root / "grade-linux"
        self.boot()
        (self.directory / "stdout.log").touch()
        (self.directory / "stderr.log").write_text("Error: unavailable (14): Transport became inactive")
        self.adapter("stop")
        self.adapter("delete")
        self.assertNotIn("tart delete", self.calls.read_text())

    def test_failed_grade_with_output_uses_normal_cleanup(self):
        self.directory = self.root / "grade-linux"
        self.boot()
        (self.directory / "stdout.log").write_text('{"passed":false}')
        (self.directory / "stderr.log").write_text("test failed")
        self.adapter("stop")
        self.adapter("delete")
        self.assertEqual(self.calls.read_text().splitlines(), ["tart run", "tart stop", "tart delete"])

    def test_release_requires_matching_stopped_local_incident_guest(self):
        self.boot()
        self.adapter("delete")
        incident = self.directory / "diagnostics/incident.json"
        tart = self.bin / "tart"
        tart.write_text('#!/bin/sh\nif [ "$1" = list ]; then cat "$INVENTORY"; '
                        'else echo "tart $1 $2" >> "$CALLS"; fi\n')
        inventory = self.root / "inventory.json"
        args = [sys.executable, str(TOOLS / "guest_diagnostics.py"), "--release", str(self.directory)]

        def release():
            return subprocess.run(args, env=dict(self.env, INVENTORY=str(inventory)), capture_output=True)

        for source, state in (("local", "running"), ("OCI", "stopped"), ("local", "stopped")):
            inventory.write_text(json.dumps([{"Source": source, "State": state, "Name": self.name}]))
            result = release()
            if source == "local" and state == "stopped":
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("tart delete " + self.name, self.calls.read_text())
            else:
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("tart delete", self.calls.read_text())
        self.assertTrue(incident.is_file())
        original = self.calls.read_text()
        incident.write_text(json.dumps({"guest": "acb-" + uuid.uuid4().hex}))
        self.assertNotEqual(release().returncode, 0)
        self.assertEqual(original, self.calls.read_text())
