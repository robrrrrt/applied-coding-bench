import unittest
import solution

class Smoke(unittest.TestCase):
    def test_existing_behavior(self):
        self.assertEqual(solution.merge(solution.Output('r',delta_text='a'), solution.Output('r',delta_text='b')).delta_text, 'ab')

if __name__ == "__main__":
    unittest.main()
