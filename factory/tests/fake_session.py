"""A stand-in for the interactive design session of `factory design`. It records its arguments, its folder
and whether it was started with SIGINT ignored in the file named by FAKE_SESSION_LOG, first. With FAKE_SESSION_SIGINT=1 it sends SIGINT to its parent,
with FAKE_SESSION_SIGNAL=<n> it kills itself with signal n, and it exits with FAKE_SESSION_EXIT (0)."""
import json
import os
import signal
import sys
import time

with open(os.environ["FAKE_SESSION_LOG"], "w", encoding="utf-8") as handle:
    json.dump({"argv": sys.argv[1:], "cwd": os.getcwd(),
               "sigint_ignored": signal.getsignal(signal.SIGINT) == signal.SIG_IGN}, handle)

if os.environ.get("FAKE_SESSION_SIGINT") == "1":
    os.kill(os.getppid(), signal.SIGINT)
    time.sleep(0.5)
elif os.environ.get("FAKE_SESSION_SIGNAL"):
    os.kill(os.getpid(), int(os.environ["FAKE_SESSION_SIGNAL"]))
    time.sleep(5)
sys.exit(int(os.environ.get("FAKE_SESSION_EXIT", "0")))
