import unittest
import solution

class Smoke(unittest.TestCase):
    def test_existing_behavior(self):
        self.assertEqual(solution.percent_value('42%'), 42.0)

if __name__ == "__main__":
    unittest.main()
