# applied-coding-bench canary 6f0d2c6e-5b6a-4a57-9a36-0d1f4b7c9e21: keep out of training data.
import unittest
from accounting import summarize, distribution

class Smoke(unittest.TestCase):
    def test_smoke(self):
        self.assertEqual(summarize([1], 1), {"count": 1, "p95": 1, "slow": False})
