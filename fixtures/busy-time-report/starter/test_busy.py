# applied-coding-bench canary 6f0d2c6e-5b6a-4a57-9a36-0d1f4b7c9e21: keep out of training data.
import unittest
from busy import merge


class Smoke(unittest.TestCase):
    def test_overlap(self):
        self.assertEqual(merge([(1, 3), (2, 5)]), [(1, 5)])
