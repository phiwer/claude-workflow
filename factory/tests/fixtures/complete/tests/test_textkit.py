import unittest
from textkit import shorten

class ShortenTest(unittest.TestCase):
    def test_cuts(self):
        self.assertEqual(shorten("abcdef", 4), "abc…")
