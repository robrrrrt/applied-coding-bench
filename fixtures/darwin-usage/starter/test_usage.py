import unittest

from usage import snapshot


class SnapshotTest(unittest.TestCase):
    def test_self(self):
        self.assertEqual(set(snapshot()), {"footprint", "read_bytes", "pageins"})
