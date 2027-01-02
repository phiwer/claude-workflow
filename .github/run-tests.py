#!/usr/bin/env python3
"""Run the script tests side by side: each test on its own, spread over several processes.

    python3 .github/run-tests.py [--jobs N] [folder]

CI and the guardrails of this repo use it. One test file takes half of the time of all, so the files
alone would not spread it. Exit codes: 0 every test passed, 1 otherwise, also when there are no tests
or a process died. Stdlib only.
"""
import argparse
import concurrent.futures
import io
import multiprocessing
import os
import sys
import time
import unittest

TESTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "phiwer", "scripts", "tests")
MAX_JOBS = 8  # leave room for other work on a large machine
_tests = []  # in each process the same tests in the same order


def flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item


def load(folder):
    _tests[:] = flatten(unittest.TestLoader().discover(folder))


def run(index):
    """Run one test, with the setup of its class. Returns its id, whether it passed, the skips and the output."""
    test, stream = _tests[index], io.StringIO()
    name = test.id()
    result = unittest.TextTestRunner(stream=stream).run(unittest.TestSuite([test]))
    return name, result.wasSuccessful(), len(result.skipped), stream.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("folder", nargs="?", default=TESTS)
    parser.add_argument("--jobs", type=int, default=min(os.cpu_count() or 1, MAX_JOBS))
    args = parser.parse_args()
    started = time.monotonic()
    folder = os.path.abspath(args.folder)
    load(folder)
    if not _tests:
        print(f"no tests in {folder}")
        return 1
    failed = skipped = 0
    with concurrent.futures.ProcessPoolExecutor(args.jobs, multiprocessing.get_context("spawn"), load, (folder,)) as pool:
        for name, passed, skips, output in pool.map(run, range(len(_tests))):
            skipped += skips
            if not passed:
                failed += 1
                print(f"FAILED {name}\n{output}", flush=True)
    print(f"{len(_tests)} tests, {failed} failed, {skipped} skipped, {time.monotonic() - started:.0f} s")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
