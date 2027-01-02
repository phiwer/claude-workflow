"""Tests for .github/run-tests.py: every test runs once, and nothing that goes wrong counts as a pass."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".github", "run-tests.py"))
HEAD = "import os, unittest\nclass T(unittest.TestCase):\n"


@unittest.skipUnless(os.path.isfile(SCRIPT), "only in the repo of the plugin")
class RunTestsTests(unittest.TestCase):

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="run-tests-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def run_tests(self, **files):
        for name, body in files.items():
            with open(os.path.join(self.tmp, name + ".py"), "w", encoding="utf-8") as handle:
                handle.write(body)
        result = subprocess.run([sys.executable, SCRIPT, "--jobs", "2", self.tmp],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return result.returncode, result.stdout.decode()

    def test_runs_each_test_of_each_file_once(self):
        body = HEAD + "".join(f"    def test_{n}(self): open({self.tmp!r} + '/log', 'a').write(self.id() + '\\n')\n"
                              for n in "ab")
        code, out = self.run_tests(test_x=body, test_y=body)
        self.assertEqual(0, code, out)
        self.assertIn("4 tests", out)
        with open(os.path.join(self.tmp, "log"), encoding="utf-8") as handle:
            self.assertEqual(["test_x.T.test_a", "test_x.T.test_b", "test_y.T.test_a", "test_y.T.test_b"],
                             sorted(handle.read().split()))

    def test_shows_a_failure_and_fails(self):
        code, out = self.run_tests(test_x=HEAD + "    def test_a(self): self.fail('broken here')\n"
                                                 "    def test_b(self): pass\n")
        self.assertEqual(1, code, out)
        self.assertIn("broken here", out)
        self.assertIn("test_x.T.test_a", out)
        self.assertIn("2 tests, 1 failed", out)

    def test_fails_for_a_failed_subtest_or_an_unexpected_success(self):
        for body in ("    def test_a(self):\n        with self.subTest('s'): self.fail('x')\n",
                     "    @unittest.expectedFailure\n    def test_a(self): pass\n"):
            with self.subTest(body):
                code, out = self.run_tests(test_x=HEAD + body)
                self.assertEqual(1, code, out)
                self.assertIn("test_x.T.test_a", out)

    def test_fails_for_a_file_that_cannot_be_imported(self):
        code, out = self.run_tests(test_x="import no_such_module\n", test_y=HEAD + "    def test_a(self): pass\n")
        self.assertEqual(1, code, out)
        self.assertIn("no_such_module", out)

    def test_fails_when_a_class_cannot_be_set_up(self):
        code, out = self.run_tests(test_x=HEAD + "    @classmethod\n    def setUpClass(cls): raise OSError('no setup')\n"
                                                 "    def test_a(self): pass\n")
        self.assertEqual(1, code, out)
        self.assertIn("no setup", out)

    def test_fails_when_a_process_dies(self):
        code, out = self.run_tests(test_x=HEAD + "    def test_a(self): os._exit(0)\n")
        self.assertNotEqual(0, code, out)

    def test_fails_without_any_test(self):
        code, out = self.run_tests()
        self.assertEqual(1, code, out)
        self.assertIn("no tests", out)

    def test_counts_skipped_tests(self):
        code, out = self.run_tests(test_x=HEAD + "    @unittest.skip('later')\n    def test_a(self): pass\n")
        self.assertEqual(0, code, out)
        self.assertIn("1 tests, 0 failed, 1 skipped", out)


if __name__ == "__main__":
    unittest.main()
