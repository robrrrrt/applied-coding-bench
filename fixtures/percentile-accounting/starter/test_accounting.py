import unittest
from accounting import summarize, distribution

class Smoke(unittest.TestCase):
    def test_smoke(self):
        self.assertEqual(summarize([1], 1), {"count": 1, "p95": 1, "slow": False})
