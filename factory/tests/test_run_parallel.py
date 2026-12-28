"""Tests for run_parallel.py, each with a folder of small tests. Run with:
python3 -m unittest discover -s factory/tests"""
import os
import subprocess
import sys
import tempfile
import unittest

RUNNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_parallel.py")
PASSES = "    def test_passes(self):\n        print('quiet')\n"


class RunParallelTest(unittest.TestCase):
    def run_tests(self, *args, env=None, **files):
        with tempfile.TemporaryDirectory() as folder:
            for name, body in files.items():
                with open(os.path.join(folder, name + ".py"), "w", encoding="utf-8") as handle:
                    handle.write("import os, subprocess, sys, unittest\n\n\nclass Small(unittest.TestCase):\n" + body)
            done = subprocess.run([sys.executable, RUNNER, "-j", "2", *args, folder], capture_output=True,
                                  text=True, encoding="utf-8", timeout=120,
                                  env={**os.environ, **(env or {})})
        self.output = done.stdout + done.stderr
        return done.returncode

    def test_all_pass(self):
        skip = "    @unittest.skip('not here')\n    def test_skipped(self):\n        pass\n"
        self.assertEqual(self.run_tests(test_a=PASSES, test_b=PASSES + skip), 0, self.output)
        self.assertIn("Ran 3 of 3 tests in ", self.output)
        self.assertIn("(1 skipped)\nOK\n", self.output)
        self.assertNotIn("quiet", self.output)

    def test_a_failure_shows_its_output_and_that_of_its_programs(self):
        fails = ("    def test_fails(self):\n        print('from the test')\n"
                 "        subprocess.run([sys.executable, '-c', 'print(\"from a program\")'])\n"
                 "        self.assertEqual(1, 2)\n")
        self.assertEqual(self.run_tests(test_a=PASSES, test_b=PASSES + fails), 1, self.output)
        for text in ("===== test_b.Small.test_fails\n", "from the test", "from a program", "1 != 2",
                     "Ran 3 of 3 tests in ", "FAILED: 1 tests\n  test_b.Small.test_fails\n"):
            self.assertIn(text, self.output)
        self.assertNotIn("quiet", self.output)

    def test_output_that_the_encoding_does_not_have(self):
        fails = "    def test_fails(self):\n        self.fail('before \\uf03a after')\n"
        self.assertEqual(self.run_tests(test_a=fails, env={"PYTHONIOENCODING": "cp1252"}), 1, self.output)
        self.assertIn("before \\uf03a after", self.output)
        self.assertIn("FAILED: 1 tests\n  test_a.Small.test_fails\n", self.output)

    def test_a_process_that_dies(self):
        dies = "    def test_dies(self):\n        os._exit(0)\n"
        self.assertEqual(self.run_tests(test_a=dies, test_b=PASSES), 1, self.output)
        self.assertIn("A test process died.", self.output)
        self.assertIn("  test_a.Small.test_dies\n", self.output)

    def test_an_interrupt_that_gets_out_of_a_test(self):
        body = "    def test_interrupted(self):\n        raise KeyboardInterrupt\n"
        self.assertEqual(self.run_tests(test_a=body, test_b=PASSES), 1, self.output)
        self.assertIn("test_a.Small.test_interrupted", self.output)

    def test_a_file_that_cannot_be_loaded(self):
        self.assertEqual(self.run_tests(test_a=PASSES, test_b="    broken(\n"), 1, self.output)
        self.assertIn("FAILED: 1 test files could not be loaded, no test was run", self.output)

    def test_no_tests(self):
        self.assertEqual(self.run_tests(), 1, self.output)
        self.assertIn("FAILED: no tests in ", self.output)

    def test_no_processes(self):
        self.assertEqual(self.run_tests("-j", "0", test_a=PASSES), 2, self.output)


if __name__ == "__main__":
    unittest.main()
