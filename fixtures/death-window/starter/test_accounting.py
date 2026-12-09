import unittest
from accounting import Accounting

class Smoke(unittest.TestCase):
    def test_smoke(self):
        a=Accounting({"p":"b"}); a.observe_death("b"); self.assertEqual(a.report()["total"],1)
