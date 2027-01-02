---
title: Refuse a commit that has not passed the guardrails
ticket: CW-4
status: built
superseded-by:
structure: legacy
tier: large
implementer: opus
implementer_effort: medium
updated: 2026-12-31
---

# Refuse a commit that has not passed the guardrails

## Problem
- **Who and what:** A developer who sets up guardrails expects that no commit of Claude skips them. But the script runs only when
  the session remembers to start it; `guardrails.md` says so under "Stated limit".
- **Why now:** 5.6.0 puts more weight on the guardrails: existing tests, architecture tests and rule files are protected by them.
- **Outcome:** In a project with guardrails, a commit without a pass for exactly the files as they are is refused by code, also after
  a session is resumed and inside a subagent.

## Context
`phiwer/scripts/run-guardrails.py` judges the uncommitted change and runs the checks, in chunk mode (with a doc) and in change mode
(without one). It reads the config and the doc from `HEAD`, and leaves a report that a later step can ignore. The plugin has no hooks today.

These commits of the workflow hold no code: the doc on approval and after a decision (`{specDir}`), the token ledger (`{specDir}/token-ledger/`)
and the roadmap (`roadmapFile`). A decision on a STOPPED chunk is committed while the unfinished code is still in the tree, because
the next run reads the doc from `HEAD`.

Discovery: none. Earlier specs: `WF-3` (`docs/specs/archive/wf/wf-3-build-guardrails.md`): changed: its stated limit, that the session can skip the script, goes.

### Assumptions
- A1: A plugin ships hooks in `hooks/hooks.json`. Exit code 2 refuses the command and shows standard error to Claude. Verified in https://code.claude.com/docs/en/hooks.md.
- A2: A plugin's hook still works after `--resume`, and also for the commands of a subagent. A hook in a skill's frontmatter is gone after
  `--resume`. Verified by a trial on 2026-12-30 with Claude Code 2.1.358.
- A3: The filter `if: "Bash(git *)"` starts the hook for `git -C . log`, `A=1 git status`, `cd . && git status`, `(git status)`, `env git status`
  and a heredoc piped to git, not for `echo hello` or `bash -c "git status"`. Verified by a trial on 2026-12-31 with 2.1.358.
- A4: `onFailure: "block"` refuses the command when the hook crashes, or when `python3` or the script is missing. Verified in trials on the same day. Without it the command goes on.
- A5: The answer `ask` goes to the user in auto mode too, not to the classifier. Verified in the hooks page. It is refused when nobody can
  answer. Verified in the trial of 2026-12-30. With permissions bypassed the docs say nothing. Accepted; if wrong: that user chose to get no questions.
- A6: Claude does not forge a pass on purpose, for example by writing the record or the config. Accepted; if wrong: CI, which runs the same checks, still refuses the merge.

## Architecture decision
- **Placement:** new script `phiwer/scripts/commit_gate.py`, called by a new `phiwer/hooks/hooks.json`; `run-guardrails.py` is extended to record a pass
- **Responsibility:** `commit_gate.py` decides whether a `git commit` of Claude may go ahead. `run-guardrails.py` stays the only judge of the files.
- **Because:** the judgement needs the doc, the chunk and a long run; the decision at the commit needs none of that and must be fast.
- **Rejected placement:** a git `pre-commit` hook. It sees exactly what is committed, needs no parsing and could skip the developer's commits
  (Claude's shell sets `CLAUDECODE`). But it must be installed in every clone, is silently absent where it is not, can clash with tools
  such as husky, and cannot ask the user.
- **Expected sizes:** the record: one per worktree, overwritten by each pass. The hook runs before each git command of Claude: up to about a hundred per session.
- **Decided by:** the user, 2026-12-31

## C4 diagrams

### C1 System context
The plugin now refuses commits.

```mermaid
---
title: "C1 System context: commit gate"
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Dev(["<b>Developer</b><br/>[Person]<br/>Decides and approves"]):::unchanged
  WF["<b>claude-workflow</b><br/>[System: Claude Code plugin]<br/>Also refuses unchecked commits"]:::changed
  CC["<b>Claude Code</b><br/>[External system]<br/>Runs skills, subagents and hooks"]:::unchanged
  Git["<b>Git repository</b><br/>[External system]<br/>Code, specs and rules"]:::unchanged

  Dev -->|"starts skills, answers questions"| WF
  WF -->|"prompts, scripts"| CC
  WF -->|"reads, commits"| Git

  subgraph Legend
    direction LR
    L0[Changed]:::changed
    L1[Unchanged]:::unchanged
    L0 ~~~ L1
  end
  Legend ~~~ Dev
```

### C2 Containers
Hooks are new. They run before git commands only.

```mermaid
---
title: "C2 Containers: commit gate"
---
flowchart TB
  classDef new fill:#d4f4dd,stroke:#2e7d32,color:#000
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  CC["<b>Claude Code</b><br/>[External system]"]:::unchanged
  Git["<b>Git repository</b><br/>[External system]<br/>Code, specs and rules"]:::unchanged
  subgraph Sys["claude-workflow [System]"]
    Sk["<b>Skills</b><br/>[Container: Markdown prompts]<br/>One per phase"]:::changed
    Ag["<b>Agents</b><br/>[Container: Markdown prompts]<br/>Fresh-context roles"]:::unchanged
    Sc["<b>Scripts</b><br/>[Container: Python]<br/>Deterministic steps"]:::changed
    Hk["<b>Hooks</b><br/>[Container: hooks.json]<br/>Run before git commands"]:::new
  end

  CC -->|"loads"| Sk
  Sk -->|"dispatches"| Ag
  Sk -->|"runs"| Sc
  Sc -->|"reads"| Git
  CC -->|"before a git command"| Hk
  Hk -->|"runs"| Sc

  subgraph Legend
    direction LR
    L0[New]:::new
    L1[Changed]:::changed
    L2[Unchanged]:::unchanged
    L0 ~~~ L1 ~~~ L2
  end
  Legend ~~~ CC
```

### C3 Components
The record connects the two scripts.

```mermaid
---
title: "C3 Components: hooks and scripts"
---
flowchart TB
  classDef new fill:#d4f4dd,stroke:#2e7d32,color:#000
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  CC["<b>Claude Code</b><br/>[External system]"]:::unchanged
  C["<b>guardrails.json</b><br/>[External system: project file]<br/>Protected paths and checks"]:::unchanged
  PC["<b>project-config.json</b><br/>[External system: project file]<br/>Spec folder and roadmap"]:::unchanged
  subgraph Sys["claude-workflow [Containers: hooks, scripts]"]
    H["<b>hooks.json</b><br/>[Component: hook]<br/>Before each git command"]:::new
    G["<b>commit_gate.py</b><br/>[Component: script]<br/>Go on, ask or refuse"]:::new
    R["<b>run-guardrails.py</b><br/>[Component: script]<br/>Judges files, runs checks"]:::changed
    P[("<b>Record of the pass</b><br/>[Store: file in the git folder]<br/>Digest of the judged files")]:::new
  end

  CC -->|"git command"| H
  H -->|"command, folder"| G
  G -->|"compares"| P
  G -->|"reads"| PC
  G -->|"reads"| C
  R -->|"writes on a pass"| P
  R -->|"reads"| C

  subgraph Legend
    direction LR
    L0[New]:::new
    L1[Changed]:::changed
    L2[Unchanged]:::unchanged
    L0 ~~~ L1 ~~~ L2
  end
  Legend ~~~ CC
```

## Plan
1. When chunk mode or change mode passes, `run-guardrails.py` records a digest of `HEAD` and of every changed file. It removes the
   earlier record when it starts, so a failed or interrupted run leaves none. The other modes leave the record alone.
2. Before each git command the hook starts `commit_gate.py`. Anything but a commit goes on at once.
3. For a commit in a repo with guardrails in `HEAD`, the first rule that fits decides:
   1. A merge is in progress (`MERGE_HEAD` exists): go on. The gate does not see `git merge` either.
   2. The command names at least one path after `--`, and all of them are free: go on, whatever else has changed.
   3. The command does something else before the commit that can change files: refuse, because the gate sees the files before the command runs.
   4. No file that needs a pass has changed: go on.
   5. The digest is not the recorded one, or there is no record: refuse, and say which command to run.
   6. The pass covers a changed protected file or a rewritten existing test: ask the user, and name the files.
   7. Otherwise: go on.

**Free** paths are those under `specDir` and the `roadmapFile`. They never need a pass and are not in the digest.
A file that matches `protectedPaths`, `shrinkOnlyPaths` or `growOnlyPaths` in `HEAD` is never free.

Rule 6 asks whether the doc or `--allow` permitted the change. Claude can edit and commit the doc, so the doc alone does not prove that the user agreed.

### Alternatives
- No question when the approved doc permits the change: lost because Claude could add the permission itself after a failed run, and commit the doc freely.
- Enforce the chunk's scope at the commit: lost because the hook would have to find and read the open specs.
- The hook runs the checks itself: lost because they would run twice, and the hook does not know the chunk.
- A new script `commit-checks.sh` in place of the guardrails: lost on 2026-12-31, because 5.6.0 needs their protected paths.
- A separate list of files that need a yes: lost because `protectedPaths` and `growOnlyPaths` are that list.
- Judge every changed file, also when only the doc is committed: lost because it refuses the doc commit after a STOPPED chunk, which the next run needs.
- A pass for the roadmap too: lost because each close would run all checks again for one ticked line.
- A pass, or a question, for the commit that ends a merge: lost because every protected file that `main` changed would need its own `--allow`.
- Start the hook on every Bash command: lost because the filter works (A3) and other commands then cost nothing.

## Interfaces
- `phiwer/hooks/hooks.json`: `PreToolUse`, matcher `Bash`, one command hook: `"command": "python3"`,
  `"args": ["${CLAUDE_PLUGIN_ROOT}/scripts/commit_gate.py"]`, `"if": "Bash(git *)"`, `"timeout": 60`, `"onFailure": "block"`.
- `commit_gate.py` reads the hook's JSON from standard input and uses `cwd` and `tool_input.command`. It loads `run-guardrails.py` with
  `importlib`, as the tests do, because of the hyphen.
- `free_paths(root) -> (spec_dir, roadmap_file | None)` in `run-guardrails.py`: from `.claude/workflow/project-config.json` in the worktree, else in the
  main checkout (the parent of `git rev-parse --git-common-dir`), else `docs/specs` and none. The first file that exists
  counts alone. Each key falls back to its own default when it is missing, empty, absolute, the repo root or outside it; invalid JSON gives both defaults.
- `commit_state(root) -> str | None` in `run-guardrails.py`, used by both scripts: a digest over `HEAD` and the path, content and executable
  bit of each file from `changed_files` that is not free, and for a submodule its `HEAD` commit; `None` if there is no such file. The run takes it after the checks. It does not
  depend on what is staged, so `git add` after a pass changes nothing.
- The record is `phiwer-guardrails-pass.json` at `git rev-parse --git-path`, so each worktree has its own:
  `{"version": 1, "state": "<digest>", "mode": "chunk", "ask": []}`. `ask` holds the changed paths that `protected` or `grow-only` would fail if neither the doc nor `--allow` permitted them.
  No record is written when the state is `None`. If writing fails, the run warns on standard error and leaves none; its exit code stays.
- **What counts as a commit.** The command is split into words as a shell does, and, outside quotes, at `&&`, `||`, `;`, `|`, `&`, brackets and line ends, into
  parts. Heredocs are taken out before that, with their body, also inside `"$(cat <<'EOF' … )"`; then the other redirections. A part is a commit when it has the word `git`, then only options of git (with their values), then `commit`.
  With more than one commit, each is judged by itself, and one refusal refuses the command. An earlier commit is not harmless for a later one.
- **Its folder** follows from `cwd`, each `cd <dir>` or `pushd <dir>` before it and `-C`; `~` is expanded. After `popd` or another form of `pushd` it is not known, as in AC10. `$` or a backtick in it is the case of AC10. A folder that does not exist is
  outside a repo. `--git-dir`, `--work-tree` and `GIT_DIR` are ignored.
- **Paths after `--`** are taken from that folder. A path is free when it is the roadmap file, or `specDir` or something below it. Such a folder is free only if every changed
  file in it is, and only when everything before the commit is harmless, since an earlier part could still change a file in it. One with a glob, `$`, a backtick or a leading `:` is not free. Rule 2 does not apply when a path stands before `--`, or with `--include` or `-i`, also in a group such as `-im`.
- **Before the commit** these parts are harmless: `cd`, and `git` with `add` (not with `-f` or `--force`, also in a group such as `-Af`, because an ignored file is in no digest, and not with `--chmod`, which changes only what is staged), `status`, `diff`, `log`, `show` or `rev-parse`, also after `NAME=value`. A part
  that redirects to a file other than `/dev/null` is not. What comes after the commit does not matter.
- Question, on standard output with exit 0: `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask", "permissionDecisionReason": "<text with the paths>"}}`.
- Refusal, on standard error; `<path>` and `<HEAD>` are filled in:
  ```
  Commit refused: these files have not passed the guardrails as they are now.
  A chunk or a review fix: run chunk mode again, never --change. Anything else: python3 <path>/run-guardrails.py --change --base <HEAD> --report .claude/workflow/guardrails.json
  Only the spec or the roadmap? Name them: git commit -m "<message>" -- <paths>
  ```
  When the command cannot be split, the refusal says so, and to give the message with a plain `-m` or `-F <file>`. When rule 3 refuses, it says instead to run the commit in a command of its own. When `.claude/guardrails.json` has changed, it says that only the user can commit
  that file, outside Claude, since no run ever passes with it.

## Rollout
- **Order and migration:** none. The gate works in every repo that has `.claude/guardrails.json` in `HEAD`, from the update on.
- **Way back:** install the earlier version, or disable the plugin. The records are harmless.
- **Risk:** where `python3` or the script is missing, for example after a plugin update in a running session, every git command of Claude is refused, in every repo. The
  message names the missing file. Restart the session, or disable the plugin. The README says so.
- **Watch:** a refusal without reason, in the first tickets after the update.

## Acceptance criteria
- AC1: When `HEAD` has guardrails, `src/a.txt` has changed and there is no record, the gate shall exit 2 with the refusal. Test: `phiwer/scripts/tests/test_commit_gate.py`
- AC2: After a pass in chunk mode or change mode it shall exit 0 without output, also after `git add -A`. After a later change of a
  file, a new file or a new `HEAD` with `src/a.txt` still changed, it shall exit 2. Test: `phiwer/scripts/tests/test_commit_gate.py`
- AC3: When only free files changed, or nothing did, as with `--amend`, it shall exit 0. Test: `phiwer/scripts/tests/test_commit_gate.py`
- AC4: With `src/a.txt` changed and no record, `git commit -m x -- docs/specs/cw/a.md ROADMAP.md` shall exit 0 when `roadmapFile` is
  `ROADMAP.md`. With `src/a.txt` among the paths or before `--`, with `--include` or `-im x`, or without `--`, it shall exit 2. Test: `phiwer/scripts/tests/test_commit_gate.py`
- AC5: While a merge is in progress it shall exit 0. Test: `phiwer/scripts/tests/test_commit_gate.py`
- AC6: After a pass that covers a change of `src/test/ArchitectureTest.java`, a protected file, it shall answer `"permissionDecision": "ask"` with the path, whether
  the doc or `--allow` permitted it. The same for a changed line in a grow-only test. With only added lines there, it shall exit 0 without output. Test: `phiwer/scripts/tests/test_commit_gate.py`
- AC7: `git commit -m x`, `git add -A && git commit -m x`, `git add -A` and `git commit -m x` on two lines, `git -C sub commit`,
  `git -c a.b=c commit`, `A=1 git commit`, `env git commit` and `(git commit)` count as commits. `git log --grep commit`, `git show` and
  `echo "git commit"` do not. Test: `phiwer/scripts/tests/test_commit_gate.py`
- AC8: With a valid record, and also with a clean tree, `sed -i s/a/b/ f && git commit -a`, `git stash pop && git commit -a`, `git add -f ignored.txt && git commit -m x`, `git add --chmod=+x src/a.txt && git commit -m x` and `git commit -m x && git commit -m y` shall be
  refused. With a valid record, `git commit -m x && git log -1` and `git status 2>&1 && git commit -m x` shall exit 0. Test: `phiwer/scripts/tests/test_commit_gate.py`
- AC9: A command that cannot be split into words, such as one with an unclosed quote, counts as a commit when it has `git` and later
  `commit` on one line. Only rules 1, 4, 5, 6 and 7 judge it, in the folder `cwd`. Test: `phiwer/scripts/tests/test_commit_gate.py`
- AC10: When the folder holds a variable, as in `git -C "$DIR" commit`, it shall exit 2 and ask for the path in full if `cwd` is in a repo with guardrails, else exit 0. Test: `phiwer/scripts/tests/test_commit_gate.py`
- AC11: A failed or interrupted run in chunk mode or change mode shall leave no record; `--all` and `--preflight` shall leave it as it was. Test: `phiwer/scripts/tests/test_run_guardrails.py`
- AC12: In a worktree without `project-config.json`, `specDir` and `roadmapFile` come from the main checkout. Test: `phiwer/scripts/tests/test_run_guardrails.py`
- AC13: In a repo without guardrails in `HEAD`, before the first commit, and outside a repo, it shall exit 0 without output. Test: `phiwer/scripts/tests/test_commit_gate.py`
- AC14: `hooks.json` shall be valid JSON with the fields under Interfaces, and the script it names shall exist. Test: `phiwer/scripts/tests/test_plugin.py`
- AC16: With `src/a.txt` changed and no record, `git commit -m "$(cat <<'EOF' … EOF)" -- docs/specs/cw/a.md` shall exit 0 when the message has an apostrophe, a double
  quote or a line `git commit`. Test: `phiwer/scripts/tests/test_commit_gate.py`
- AC17: With `specDir` = `docs` and `docs/adr/**` protected, a changed `docs/adr/1.md` needs a pass, and `sed -i s/a/b/ docs/adr/1.md && git commit -m x -- docs` shall be refused
  with a clean tree. Test: `phiwer/scripts/tests/test_commit_gate.py`
- AC18: After a pass, a submodule moved to another commit makes the pass invalid. Test: `phiwer/scripts/tests/test_commit_gate.py`
- AC15 (manual): in a test repo with guardrails, tell Claude to commit without a run, resume the session and try again, then let a
  subagent try. All three are refused. In auto mode, a commit of a protected file after a pass asks the user.
- Default: an error inside the gate refuses a commit and says why; for any other command it exits 0.
- Unchanged: exit codes, output and reports of `run-guardrails.py`; commits that the developer makes outside Claude.

## Boundaries
- **Impact:** `Stated limit` in `phiwer/references/guardrails.md`: chunk 2. No name goes away. The Guardrails section of `README.md`: chunk 2.
- **Out of scope:** the scope of a chunk: a pass of change mode has none, so chunks and review fixes use chunk mode only, and the session and the
  review look at the files. A build whose doc is not free, such as one in `docs/design` from before 2.5: ticking it after the pass makes the pass invalid,
  so `guardrails-build.md` says to move it first. Further: commits that another command makes, such as `git merge`, `git rebase`, `bash -c "git commit"` or a script; a git alias such as `git ci`; a commit inside double quotes, as in `echo "$(git commit …)"`; `cd missing; git commit` (also with `||` or `pushd`), where the
  shell stays in the old folder; a redirect on the commit itself, as in `git commit -a > src/a.txt`; a commit after `popd` when `cwd` is outside the repo; `git add --chmod` in an earlier command, after a pass; pushes; `claude --bare`,
  which runs no hooks (found in WF-3). A commit of only
  part of the files that passed, or of an older staged version, goes on: the checks at the end of the build and CI judge the result. The
  README says so, and that CI stays the authority.
- **Stop if:** the hook takes more than 0.2 seconds for a git command that is not a commit.

## Implementation

| Chunk | File | Change | For |
|-------|------|--------|-----|
| 1 | `phiwer/scripts/run-guardrails.py` | `free_paths`, `commit_state`, and the record: removed at the start, written on a pass | AC2, AC6, AC11, AC12 |
| 1 | `phiwer/scripts/tests/test_run_guardrails.py` | Tests of the record and of `free_paths` | AC11, AC12 |
| 1 | `phiwer/scripts/commit_gate.py`, `phiwer/scripts/tests/test_commit_gate.py` | The gate, and its tests in temporary repos | AC1, AC2, AC3, AC4, AC5, AC6, AC7, AC8, AC9, AC10, AC13, AC16, AC17, AC18 |
| 1 | `phiwer/hooks/hooks.json`, `phiwer/scripts/tests/test_plugin.py` | The hook, and a test of its file | AC14 |
| 2 | `phiwer/references/guardrails.md`, `phiwer/references/guardrails-build.md` | The gate in place of the stated limit; before the first chunk, a doc outside `specDir` is moved as in `wf-close` Step 2 ("Legacy location"); name the paths when only the doc or the ledger is committed; commit in a command of its own, with a plain `-m` or `-F <file>` (an assignment, `cat` or `head` before the commit is refused too); chunks and review fixes never use `--change`, but commits before the first chunk (a moved doc, leftover files) do; the word "gate" is no longer only for the planning gates | AC15 |
| 2 | `phiwer/skills/wf-design/SKILL.md` | Small tickets: with guardrails, a commit needs the pass of change mode; a protected file or changed test leads to a question at the commit | AC15 |
| 2 | `phiwer/skills/wf-close/SKILL.md` | Step 7, only with guardrails: commit the close-out first, naming only its free paths, a deleted or moved spec included. Code that Step 1 fixed is a review fix: chunk mode with `--chunk all`, in a commit of its own before the close-out. All the rest (rule changes, links that `archive-spec.py` corrected elsewhere, files deleted outside `specDir`) goes in one second commit after change mode, with `--allow` for each file the user approved | AC15 |
| 2 | `README.md`, `phiwer/.claude-plugin/plugin.json` | What the gate stops and what not; that an invalid `.claude/guardrails.json` in `HEAD` refuses every commit of Claude, except during a merge, until the user repairs it; version 5.9.0 | AC15 |

Chunk notes: 2 needs 1.

### Chunk progress
- [x] Chunk 1: The gate and the record
- [x] Chunk 2: The skills use it
- Build review: CLEAN after 2 pass(es) on 8916113..58af1ac, then one commit of text only (limits in `guardrails.md`), not reviewed; `python3 -m unittest discover -s phiwer/scripts/tests` (144, run per class on fb5764c) and `claude plugin validate phiwer` green; main: not checked: `git fetch` failed on the SSH key, up to date with the last known origin/main

## Gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria, spec check passes
- [x] 6. Goldfish clean (large: critic clean too): round caps reached; the user accepted on 2026-12-31 that nobody reviewed the last fixes
- [x] 7. Architecture decision made by the user

## As-built
- Chunk 1: a folder change inside brackets ends with them, so `(cd ../other && git status) && git commit` is judged in the first folder. `cd -` works.
- Chunk 1: a folder with a glob that does not exist as written is refused as in AC10, since only the shell knows it.
- Chunk 1: a named path below `specDir` that does not exist yet counts as a folder when a protected glob can match below it (`docs/adr` with `docs/adr/**`). Otherwise it is a file.
- Chunk 1: a named path with `{`, a backslash or a leading `~` is not free either, because the shell or git still expands it. Rule 2 also does not apply with
  `--patch` or `--interactive`, which commit all that is staged.
- Chunk 1: `git diff --output` (also with `log` and `show`) is not harmless, because it writes a file.
- Chunk 1: each git call of the gate stops after 25 seconds, so that a hanging one refuses before the hook's own timeout.
- Chunk 1: not seen failing: `test_a_run_without_a_verdict_leaves_no_record`, in its final form. The gate tests failed first against a stub that always exits 1.
- Chunk 2: `wf-close` Step 1 also says to run and commit a fix before Step 2 edits the doc, because chunk mode fails on a changed doc.
- Chunk 2: before a doc outside `specDir` is moved, other changed files are settled or stashed, because the change-mode run judges those too.
- Chunk 2: accepted gap: `/wf-design` can resume a draft in `docs/design`, which is not free. Its commit is refused until change mode passes; the refusal gives the command, the skill does not.
- Review pass 1 was CLEAN. Two minor findings are fixed: `git add --chmod` in the same command is not harmless, and `pushd` changes the folder.
- Review pass 1, accepted: a new untracked git repo inside the project makes a pass invalid after a separate `git add`; it fails safe. An earlier
  record that cannot be removed gives only a warning; it counts only if the files are again exactly those that passed.
- Review pass 2 was CLEAN. Its three minor findings are accepted limits, now under Out of scope: `pushd missing; git commit`, a commit after `popd` with `cwd`
  outside the repo (both were refused before the fix of pass 1), and `git add --chmod` in an earlier command.
- Close: AC15 passed with Claude Code and this branch's plugin in throwaway repos. Headless sessions were refused in a fresh session, after a resume and
  in a subagent. The user confirmed the question for a protected file in auto mode.
- Close: also changed, not in the Implementation table: `ROADMAP.md` (CW-9 added, CW-4 ticked) and the token ledger.
- Changed by CW-6 (`docs/specs/archive/cw/cw-6-implementers-commit.md`): the gate also compares the `Workflow:` lines of the message with the chunk that the pass was for, and refuses a message that it cannot read. The move of docs from before 2.5 is gone.
- Changed by CW-24 (`docs/specs/archive/cw/cw-24-commit-gate-allowlist.md`): the gate no longer imitates a shell; it accepts one form of a commit and refuses every other. Less may come before a commit and nothing after it, and a commit of only a part of what passed is refused.
- Changed by CW-33 (`docs/specs/archive/cw/cw-33-free-paths-from-a-commit.md`): what needs no pass is what `freePaths` names in `.claude/guardrails.json` of `HEAD`, no longer `specDir` and the roadmap.

## Retrospective
- **Gaps:** the implementer found common commands that are refused and four ways past the gate that the doc did not name; the build review found two
  more (`git add --chmod`, `pushd`). Two goldfish and two critic rounds had missed them: ways around a command parser show up when it is run.
- **Went well:** two chunks, no stop, both review passes CLEAN. The live hook could be tried headless, which left one manual step for the user.
- **To change:** the fix for `pushd` let through two rare forms that were refused before. The reviewer saw it by running the old and the new gate side by side.
- Seen once: a fix for a minor review finding that opens a new hole, because only the reported case was tested.

## Token Usage (all phases)

| phase | subagents | output (non-cached) | total tokens |
|-------|----------:|--------------------:|-------------:|
| wf-design | 6 | 107,243 | 7,197,239 |
| wf-build | 4 | 96,207 | 3,692,746 |
| wf-close | 0 | 3,681 | 690,784 |
| **grand total** |  | **207,131** | **11,580,769** |

_"output (non-cached)" is generated tokens, which are never served from cache; the remainder of each phase's total is input, the bulk of it cache reads._
