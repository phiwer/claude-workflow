import unittest

import textkit


class ShortenTest(unittest.TestCase):
    def test_cuts(self):
        self.assertEqual(textkit.shorten("abcdef", 3), "abc")
