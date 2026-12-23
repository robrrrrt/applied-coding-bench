import unittest
import solution

class Smoke(unittest.TestCase):
    def test_existing_behavior(self):
        self.assertEqual(solution.Parser().finish(), ('', ''))

if __name__ == "__main__":
    unittest.main()
