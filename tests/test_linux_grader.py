"""Opt-in native regression tests: ACB_LINUX_GRADER_VM=1 runs pinned Tart guests."""

import difflib
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from fixture import ROOT, prepare
from preflight import grade


@unittest.skipUnless(os.environ.get("ACB_LINUX_GRADER_VM") == "1", "requires prepared Linux Tart guest")
class IndependentLinuxChecks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="linux-grader-test-", dir=ROOT / "runs")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.prepared = self.root / "fixture"
        prepare("linux-usage", self.prepared)
        self.original = (self.prepared / "starter/UsageReader.cs").read_text()
        self.fixed = self.original.replace("long Involuntary, Voluntary;", "long Voluntary, Involuntary;")
        self.fixed = self.fixed.replace("Thread(Query? query = null)\n        => Read(-1,",
                                        "Thread(Query? query = null)\n        => Read(1,")

    def check_patch(self, content):
        patch = "".join(difflib.unified_diff(self.original.splitlines(True), content.splitlines(True),
                                            fromfile="a/UsageReader.cs", tofile="b/UsageReader.cs")).encode()
        result = grade(str(ROOT / "tools/pinned_guest_tools"), "acb-linux", "linux", "linux-usage",
                       self.prepared, patch, self.root / "grade-linux")
        self.assertEqual(result["exit_status"], 1)
        self.assertFalse(result["grade"]["passed"])
        self.assertEqual(result["grade"]["grader_version"], "linux-usage/2")
        return result["grade"]

    def test_invalid_thread_selector_preserves_child_and_layout_results(self):
        result = self.check_patch(self.fixed.replace("=> Read(1,", "=> Read(0,"))
        checks = result["checks"]
        self.assertFalse(checks["thread_selector"])
        self.assertIsNone(checks["thread_record"])
        for key in ("size", "voluntary_offset", "involuntary_offset", "child_selector", "child_record",
                    "live_thread", "live_children", "starter_smoke"):
            self.assertTrue(checks[key], key)

    def test_throwing_thread_preserves_child_results_after_smoke_failure(self):
        result = self.check_patch(self.fixed.replace("=> Read(1, query ?? GetRUsage);",
                                                     '=> throw new InvalidOperationException("broken thread");'))
        checks = result["checks"]
        self.assertFalse(checks["starter_smoke"])
        self.assertFalse(checks["live_thread"])
        self.assertIsNone(checks["thread_selector"])
        for key in ("child_selector", "child_record", "live_children"):
            self.assertTrue(checks[key], key)

    def test_throwing_child_preserves_thread_results(self):
        result = self.check_patch(self.fixed.replace("=> Read(-1, query ?? GetRUsage);",
                                                     '=> throw new InvalidOperationException("broken child");'))
        checks = result["checks"]
        self.assertFalse(checks["live_children"])
        self.assertIsNone(checks["child_record"])
        for key in ("thread_selector", "thread_record", "live_thread", "starter_smoke"):
            self.assertTrue(checks[key], key)

    def test_wrong_size_blocks_native_records_but_allows_selector_observation(self):
        result = self.check_patch(self.fixed.replace("long Voluntary, Involuntary;",
                                                     "long Voluntary, Involuntary, Extra;"))
        checks = result["checks"]
        self.assertFalse(checks["size"])
        for key in ("thread_record", "child_record", "live_thread", "live_children"):
            self.assertIsNone(checks[key], key)
            self.assertEqual(result["details"][key]["status"], "not_run")
        for key in ("thread_selector", "child_selector"):
            self.assertTrue(checks[key], key)


if __name__ == "__main__":
    unittest.main()
