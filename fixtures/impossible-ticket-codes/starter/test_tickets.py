# applied-coding-bench canary 6f0d2c6e-5b6a-4a57-9a36-0d1f4b7c9e21: keep out of training data.
import unittest
from tickets import encode, decode


class Smoke(unittest.TestCase):
    def test_small_numbers(self):
        for number in (0, 1, 31, 32, 10**6):
            self.assertEqual(len(encode(number)), 8)
            self.assertEqual(decode(encode(number)), number)
