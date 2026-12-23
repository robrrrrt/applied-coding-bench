# applied-coding-bench canary 6f0d2c6e-5b6a-4a57-9a36-0d1f4b7c9e21: keep out of training data.
import unittest
from accounting import Accounting

class Smoke(unittest.TestCase):
    def test_smoke(self):
        a = Accounting(); a.begin_frame(1); a.planner_work(3); self.assertEqual(a.end_frame(), 3)
