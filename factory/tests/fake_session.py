"""A stand-in for the interactive session of `factory design` and `factory close`. It records its arguments,
its folder and whether it was started with SIGINT ignored in the file named by FAKE_SESSION_LOG, first,
and, for each path in the JSON list FAKE_SESSION_SEE, whether it exists. With FAKE_SESSION_SIGINT=1 it
sends SIGINT to its parent, with FAKE_SESSION_SIGNAL=<n> it kills itself with signal n, and it exits with
FAKE_SESSION_EXIT (0).

Before it exits, FAKE_SESSION_COMMIT, a JSON object {"message": ..., "files": {path: text}}, has it write
those files and commit them, and then FAKE_SESSION_WRITE, a JSON object {path: text}, has it write files
without committing them. Paths are relative to its folder."""
import json
import os
import signal
import subprocess
import sys
import time


def write(files):
    for path, text in files.items():
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)


with open(os.environ["FAKE_SESSION_LOG"], "w", encoding="utf-8") as handle:
    json.dump({"argv": sys.argv[1:], "cwd": os.getcwd(),
               "sigint_ignored": signal.getsignal(signal.SIGINT) == signal.SIG_IGN,
               "seen": {path: os.path.exists(path) for path in json.loads(os.environ.get("FAKE_SESSION_SEE", "[]"))}},
              handle)

if os.environ.get("FAKE_SESSION_COMMIT"):
    commit = json.loads(os.environ["FAKE_SESSION_COMMIT"])
    write(commit["files"])
    subprocess.run(["git", "add", "--", *commit["files"]], check=True)
    subprocess.run(["git", "commit", "-q", "-m", commit["message"]], check=True)
write(json.loads(os.environ.get("FAKE_SESSION_WRITE", "{}")))

if os.environ.get("FAKE_SESSION_SIGINT") == "1":
    os.kill(os.getppid(), signal.SIGINT)
    time.sleep(0.5)
elif os.environ.get("FAKE_SESSION_SIGNAL"):
    os.kill(os.getpid(), int(os.environ["FAKE_SESSION_SIGNAL"]))
    time.sleep(5)
sys.exit(int(os.environ.get("FAKE_SESSION_EXIT", "0")))
