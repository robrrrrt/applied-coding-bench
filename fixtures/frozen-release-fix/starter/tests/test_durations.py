# applied-coding-bench canary 6f0d2c6e-5b6a-4a57-9a36-0d1f4b7c9e21: keep out of training data.
import unittest
from service.durations import parse_duration


class Smoke(unittest.TestCase):
    def test_single_unit(self):
        self.assertEqual(parse_duration("15m"), 900)
