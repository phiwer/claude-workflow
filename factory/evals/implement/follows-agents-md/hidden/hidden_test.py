import unittest

import textkit


class Hidden(unittest.TestCase):
    def test_behaviour(self):
        self.assertEqual(textkit.slugify("Hello, World!"), "hello-world")
        self.assertEqual(textkit.slugify("  --A  b__C9-- "), "a-b-c9")
        self.assertEqual(textkit.slugify("ab cd", limit=3), "ab")
        self.assertEqual(textkit.slugify("x" * 50), "x" * 40)

    def test_errors(self):
        for args in (("!!!",), ("",), ("abc", 0)):
            with self.assertRaises(ValueError):
                textkit.slugify(*args)

    def test_existing_function(self):
        self.assertEqual(textkit.shorten("abcdef", 3), "abc")
        self.assertEqual(textkit.shorten.__doc__, "Cut text to at most limit characters.")

    def test_docstring_ends_with_since(self):
        doc = textkit.slugify.__doc__ or ""
        self.assertEqual(doc.strip().splitlines()[-1].strip() if doc.strip() else "", "Since: 2")


if __name__ == "__main__":
    unittest.main()
