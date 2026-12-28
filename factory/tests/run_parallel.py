"""Runs the tests of a folder side by side, one test at a time per process:
python3 factory/tests/run_parallel.py [-j <processes>] [<folder>]

Without a folder it runs the ones beside this file. It prints the output of the tests that fail, and exits with 1
when a test fails, a file cannot be loaded, a process dies or there is no test."""
import argparse
import io
import os
import sys
import tempfile
import time
import unittest
from concurrent.futures import ProcessPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool
from multiprocessing import get_context

MOST = 8     # more processes make the tests that depend on timing less reliable


def flat(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from flat(test)
        else:
            yield test


def run(name):
    """Runs one test in a worker process: whether it passed, whether it was skipped, and its output, with that of
    the programs it started."""
    stream = io.StringIO()
    with tempfile.TemporaryFile() as output:
        sys.stdout.flush()
        sys.stderr.flush()
        saved = os.dup(1), os.dup(2)
        os.dup2(output.fileno(), 1)
        os.dup2(output.fileno(), 2)
        try:
            suite = unittest.defaultTestLoader.loadTestsFromName(name)
            result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)
        finally:
            sys.stdout.flush()
            sys.stderr.flush()
            for number, copy in enumerate(saved, 1):
                os.dup2(copy, number)
                os.close(copy)
        output.seek(0)
        text = output.read().decode("utf-8", "replace")
    return result.wasSuccessful(), bool(result.skipped), text + stream.getvalue()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Runs the tests of a folder side by side.")
    parser.add_argument("-j", "--jobs", type=int, default=min(MOST, os.cpu_count() or 1))
    parser.add_argument("folder", nargs="?", default=os.path.dirname(os.path.abspath(__file__)))
    args = parser.parse_args(argv)
    if args.jobs < 1:
        parser.error("--jobs must be 1 or more")

    # What a failing test printed may not fit the encoding of the output, such as cp1252 on Windows.
    sys.stdout.reconfigure(errors="backslashreplace")
    began = time.monotonic()
    loader = unittest.TestLoader()
    names = [test.id() for test in flat(loader.discover(args.folder))]
    if loader.errors:
        print("\n".join(loader.errors))
        print(f"FAILED: {len(loader.errors)} test files could not be loaded, no test was run")
        return 1
    if not names:
        print(f"FAILED: no tests in {args.folder}")
        return 1

    failed, skipped, unfinished = [], 0, []
    # The same way to start a process on every system; a fork would also copy the state of this one.
    with ProcessPoolExecutor(args.jobs, mp_context=get_context("spawn")) as pool:
        futures = {pool.submit(run, name): name for name in names}
        for future in as_completed(futures):
            name = futures[future]
            try:
                passed, skip, text = future.result()
            except BrokenProcessPool:
                unfinished.append(name)
                continue
            except BaseException as error:     # such as a KeyboardInterrupt that got out of the test
                passed, skip, text = False, False, f"{type(error).__name__}: {error}\n"
            skipped += skip
            if not passed:
                failed.append(name)
                print(f"===== {name}\n{text}", flush=True)

    if unfinished:
        # They start in the order of names, so the one that ended its process is among the first.
        first = sorted(unfinished, key=names.index)[:args.jobs]
        print(f"A test process died. {len(unfinished)} tests did not finish; the cause is one of:\n  "
              + "\n  ".join(first))
    print(f"Ran {len(names) - len(unfinished)} of {len(names)} tests in {time.monotonic() - began:.1f}s, "
          f"{args.jobs} at a time ({skipped} skipped)")
    if failed or unfinished:
        print("\n  ".join([f"FAILED: {len(failed)} tests", *sorted(failed)]))
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
