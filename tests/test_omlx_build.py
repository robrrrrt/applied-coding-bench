from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import deployment
import omlx_build


class OmlxBuild(unittest.TestCase):
    def test_published_patch_matches_the_environment_pin(self):
        pins = deployment.environment()["omlx_source"]
        self.assertEqual(deployment.sha256(omlx_build.PATCH), pins["backend_patch_sha256"])

    def test_changed_patch_is_refused_before_cloning(self):
        env = deployment.environment()
        env["omlx_source"]["backend_patch_sha256"] = "0" * 64
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError, "patch series"):
                omlx_build.source_tree(Path(d) / "src", env)
            self.assertFalse((Path(d) / "src").exists())


if __name__ == "__main__":
    unittest.main()
