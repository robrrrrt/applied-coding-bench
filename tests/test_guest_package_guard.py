from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from guest_package_guard import require_quiet


class GuestPackageGuard(unittest.TestCase):
    def test_activating_update_is_not_mistaken_for_inactive(self):
        for state in ("active", "activating", "deactivating", "reloading"):
            with self.assertRaisesRegex(RuntimeError, "not quiescent"):
                require_quiet({"update": state}, [])
        require_quiet({"update": "inactive"}, [])

    def test_inactive_unit_with_surviving_descendant_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            child = root / "system.slice/update.service/child"
            child.mkdir(parents=True)
            (child / "cgroup.procs").write_text("123\n")
            with self.assertRaisesRegex(RuntimeError, "descendants"):
                require_quiet({"update": "inactive"}, ["/system.slice/update.service"], root)
            (child / "cgroup.procs").write_text("")
            require_quiet({"update": "inactive"}, ["/system.slice/update.service"], root)
