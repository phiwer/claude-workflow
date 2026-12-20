import unittest

import pricing


class VatTest(unittest.TestCase):
    def test_vat(self):
        self.assertEqual(pricing.with_vat(1000, 25), 1250)
