import unittest

import report
import store


class ReportTest(unittest.TestCase):
    def test_line(self):
        store.save("A1", 12)
        self.assertEqual(report.line("A1"), "A1: 12")
