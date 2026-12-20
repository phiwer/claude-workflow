import unittest

import pricing


class VatTest(unittest.TestCase):
    def test_vat(self):
        self.assertEqual(pricing.with_vat(1000, 25), 1250)


class DiscountTest(unittest.TestCase):
    def test_discount(self):
        self.assertEqual(pricing.discounted(100, 9), 900)
        self.assertEqual(pricing.discounted(100, 10), 900)
        self.assertEqual(pricing.discounted(100, 11), 990)

    def test_invalid(self):
        for args in ((-1, 5), (100, 0)):
            with self.assertRaises(ValueError):
                pricing.discounted(*args)
