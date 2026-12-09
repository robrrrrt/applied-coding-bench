import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import bench
from fixture_qualification import input_pins


class QualificationIntegrity(unittest.TestCase):
    def setup(self, root, rows):
        summary = root / "qualification/darwin-usage/summary.json"
        summary.parent.mkdir(parents=True)
        summary.write_text(json.dumps(rows))
        lock = root / "lock.json"
        lock.write_text(json.dumps({"qualifications": {"darwin-usage": {
            "summary_sha256": bench.sha(summary), "inputs": input_pins("darwin-usage")}}}))
        cfg = {"environment": {"qualification": str(root / "qualification"), "lock": str(lock),
                               "darwin_base": "acb-darwin"}}
        return cfg, summary

    def test_pins_cover_fixture_grader_and_shared_tools(self):
        pins = input_pins("darwin-usage")
        self.assertIn("fixtures/darwin-usage/grade.py", pins)
        self.assertIn("tools/preflight.py", pins)

    def test_qualification_requires_both_cases_on_the_configured_guest(self):
        rows = [{"platform": "darwin", "case": c, "qualified": True, "base": "acb-darwin", "starter_sha256": "x"}
                for c in ("starter", "reference")]
        with tempfile.TemporaryDirectory() as d:
            cfg, summary = self.setup(Path(d), rows)
            row = {"slug": "darwin-usage"}
            self.assertEqual(bench.qualification(cfg, row), summary)
            cfg["environment"]["darwin_base"] = "other"
            with self.assertRaisesRegex(ValueError, "Missing qualification"):
                bench.qualification(cfg, row)

    def test_changed_inputs_or_summary_are_rejected(self):
        rows = [{"platform": "darwin", "case": c, "qualified": True, "base": "acb-darwin"} for c in ("starter", "reference")]
        with tempfile.TemporaryDirectory() as d:
            cfg, summary = self.setup(Path(d), rows)
            with patch("fixture_qualification.input_pins", return_value={"changed": "source"}):
                with self.assertRaisesRegex(ValueError, "changed"):
                    bench.qualification(cfg, {"slug": "darwin-usage"})
            summary.write_text("[]")
            with self.assertRaisesRegex(ValueError, "changed"):
                bench.qualification(cfg, {"slug": "darwin-usage"})


if __name__ == "__main__":
    unittest.main()
