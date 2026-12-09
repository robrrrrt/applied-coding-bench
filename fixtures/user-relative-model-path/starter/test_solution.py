import unittest
import solution

class Smoke(unittest.TestCase):
    def test_existing_behavior(self):
        self.assertEqual(solution.configured_path('org/model', '/tmp/home'), 'org/model')

if __name__ == "__main__":
    unittest.main()
