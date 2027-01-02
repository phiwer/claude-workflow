# Guardrails during a build

For the `/wf-build` session, only when guardrails are active. The implementer runs the guardrails for its
chunk, repairs what they find and commits; its own instructions say how. This file is about what the
session does itself. What the script judges is in `guardrails.md`; you don't need that file to build.

`{GR}` = `{PLUGIN_ROOT}/scripts/run-guardrails.py`. If it does not exist, tell the user and dispatch nothing. It
reads the config and the doc from commits, so what is not committed does not count.

## Every commit

A hook, the commit gate, refuses a commit when the files are not exactly the ones that passed the last run, when it
leaves out one of them, or when its message names a chunk that the pass was not for. It reads a commit in one form only.
A refusal says what to do. Do that, or ask the user; never commit in another way.

- **A command of its own:** `git add -- <paths> && git commit -m "<message>"`, with a plain `-m` or
  `-F <file>`. Nothing else goes before the commit or after it: an assignment, `cat`, `head` or `&& git log` is refused too. So is
  any other option, such as `-a` or `--amend`.
- **Every changed file in it:** `git add` names all that changed, also new and deleted files. Only the files that need no pass,
  those under `freePaths` in the config of `HEAD` (by default `docs/specs/**`), may be left out. If another file does not belong in the commit, ask the user.
- **Only the doc or the ledger:** name the paths. Then no pass is needed when `freePaths` covers them, also with unfinished code in
  the tree: `git add -- <paths> && git commit -m "<message>" -- <paths>`. Refused because the spec folder is not in `freePaths`? Ask
  the user to add it in `.claude/guardrails.json` and to commit that in this branch, outside Claude.
- **A chunk or a review fix:** only the implementer commits these, after a pass of chunk mode. Never write a
  `Workflow:` line yourself.
- **Anything else before the first chunk**, such as leftover files: a pass of change mode, from
  the repo (or worktree) root. `--allow <path>` only for a protected file or existing test that the user
  accepts:
  ```bash
  python3 "{GR}" --change --base {git rev-parse HEAD} --report ".claude/workflow/{TICKET}-guardrails.json"
  ```
- **A question to the user** at the commit is expected when the pass covers a protected file or a changed
  existing test, also for a commit of an implementer. If they say no, nothing is committed: ask how to go on.
- A pass holds for one commit, since the next one has a new `HEAD`.

## Before the first chunk

1. **The doc is committed.** `/wf-design` commits it on approval. If the doc is not in `HEAD` or differs
   from it, show the user what differs and let them choose between committing and restoring it. If git
   ignores the doc, guardrails can't work: tell the user, and dispatch nothing.
2. **Preflight**, from the repo (or worktree) root:
   ```bash
   python3 "{GR}" --preflight --doc "{doc path}" --report ".claude/workflow/{TICKET}-guardrails.json"
   ```
   Exit 2: show the summary and dispatch nothing until it is fixed. Otherwise show the user which
   protected files and which existing tests the doc allows the build to change, and any warnings.
3. **Attempts** in the brief is `maxAttempts` in `git show HEAD:.claude/guardrails.json`, or 3 without one.

Never change a check, a protected file or an existing test to get a pass: those are the user's decisions.
