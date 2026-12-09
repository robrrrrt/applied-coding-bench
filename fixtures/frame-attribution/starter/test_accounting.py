import unittest
from accounting import Accounting

class Smoke(unittest.TestCase):
    def test_smoke(self):
        a = Accounting(); a.begin_frame(1); a.planner_work(3); self.assertEqual(a.end_frame(), 3)
