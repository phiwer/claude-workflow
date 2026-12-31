# Guardrails during a build

For the `/wf-build` session, only when guardrails are active. What the script judges is in
`guardrails.md`; you don't need that file to build.

`{GR}` = `{SKILL_DIR}/../../scripts/run-guardrails.py` (`{SKILL_DIR}` = the "Base directory for this
skill" shown when this skill loaded). If it does not exist, tell the user and dispatch nothing. It
reads the config and the doc from commits, so what is not committed does not count.

## Every commit

A hook, the commit gate, refuses a commit when the files are not exactly the ones that passed the last run.
A refusal says what to do. Do that, or ask the user; never commit in another way.

- **A command of its own:** `git add -- <paths> && git commit -m "<message>"`, with a plain `-m` or
  `-F <file>`. Nothing else goes before the commit: an assignment, `cat` or `head` is refused too.
- **Only the doc or the ledger:** name the paths. Then no pass is needed, also with unfinished code in the tree:
  `git add -- <paths> && git commit -m "<message>" -- <paths>`.
- **A chunk or a review fix:** a pass of chunk mode ("Every chunk"). Never use `--change` for these: it does
  not judge the scope.
- **Anything else before the first chunk**, such as a moved doc or leftover files: a pass of change mode, from
  the repo (or worktree) root. `--allow <path>` only for a protected file or existing test that the user
  accepts:
  ```bash
  python3 "{GR}" --change --base {git rev-parse HEAD} --report ".claude/workflow/{TICKET}-guardrails.json"
  ```
- **A question to the user** at the commit is expected when the pass covers a protected file or a changed
  existing test. If they say no, commit nothing and ask how to go on.
- A pass holds for one commit, since the next one has a new `HEAD`.

## Before the first chunk

1. **The doc is committed.** `/wf-design` commits it on approval. If the doc is not in `HEAD` or differs
   from it, show the user what differs and let them choose between committing and restoring it. If git
   ignores the doc, guardrails can't work: tell the user, and dispatch nothing.
2. **The doc is under `specDir`.** If not (planned before 2.5), ticking a chunk would make its pass invalid.
   Move it now, as in `{SKILL_DIR}/../wf-close/SKILL.md` Step 2, "Legacy location", and use the new path from here
   on. Commit the move after a pass of change mode. That run judges every changed file, so if there are others,
   ask the user to settle or stash them first.
3. **Preflight**, from the repo (or worktree) root:
   ```bash
   python3 "{GR}" --preflight --doc "{doc path}" --report ".claude/workflow/{TICKET}-guardrails.json"
   ```
   Exit 2: show the summary and dispatch nothing until it is fixed. Otherwise show the user which
   protected files and which existing tests the doc allows the build to change, and any warnings.
4. **Clean tree.** If the preflight lists dirty files, ask the user. Files of an interrupted chunk
   can stay: start that chunk at the guardrail run, as attempt 1. Anything else is committed
   (by you, after a pass of change mode), stashed or removed first, as they choose. Never delete files yourself.

## Every chunk

Build one chunk at a time, whatever the chunk notes say.

1. **Base.** Before the dispatch, note `git rev-parse HEAD`. Commit nothing until the run is over.
2. **Run** after DONE. Only you edit the doc, so first undo any edit of it with
   `git checkout HEAD -- <doc>`. Then:
   ```bash
   python3 "{GR}" --doc "{doc path}" --chunk {n} --base {base} --attempt {k} --report ".claude/workflow/{TICKET}-guardrails.json"
   ```
   Set the Bash timeout above the sum of the checks' `timeoutSec` (default 600 each); if that sum is
   over 9 minutes, use `run_in_background` and wait for the notice.
3. **Act on the exit code.**
   - `0`: review and commit. If you change a file after the pass, run it again before you commit.
   - `1`, and `k` is below `maxAttempts` (default 3): dispatch a new implementer with the same two
     lines plus `Guardrails: {report path}`. It continues on the files as they are. Then run again
     with the same base and `k` + 1.
   - **Stop and ask the user** in every other case: the last attempt failed, `unexpected-commit`
     (the implementer committed; never retry that), exit 2, or no report. Commit nothing and start no
     other chunk. Once it is solved, note a new base, run again as attempt 1, and commit only on a
     pass.
4. **Commit.** After the pass, write the deviations and doc gaps from the report into the doc, tick
   the chunk with its attempts (`- [x] Chunk 2: … (attempts: 3)`), and commit doc and code together. The
   edit of the doc leaves the pass valid.

Never change a check, a protected file or an existing test to get a pass, and never commit without
one: those are the user's decisions. Any other edit of the doc (a decision after STOPPED, a finding
from the review) is a commit of its own that names the doc, made before you note the base. So is every ledger write
(`{TICKET} Record token usage`).
