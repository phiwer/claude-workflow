import unittest
from report import report_line

class ReportTest(unittest.TestCase):
    def test_line(self):
        self.assertEqual(report_line("a"), "* a")
