---
type: Spec
spec_format: 1
id: WF-26
version: 1
---

# Read every branch name from its full ref, enforced by a check

## Design gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria
- [x] 6. Goldfish clean (large: critic clean too)

## Problem
When a tag has the same name as a branch, git's short form of the branch name is no longer the branch
name: it prints `heads/<name>` or `remotes/origin/<name>`. WF-23 made this mistake twice, once in the
factory's code and once in the text of `/wf-close`. The rule against it, GIT-1 in `CLAUDE.md`, is only
prose, so nothing stops a third time. Two uses are left in the factory. In a repo with such a tag, one of
them gets the default branch wrong, and the other tells the developer to go on in a branch name that git
does not list.

## Context
**The two uses left.**
- `default_branch(root)` in `factory/common.py` runs `git symbolic-ref -q --short refs/remotes/origin/HEAD`
  and drops everything up to the first `/`. This gives `main` from `origin/main`. With a tag named
  `origin/main`, git prints `remotes/origin/main`, and the function returns `origin/main`. Its callers then
  look for refs that do not exist, such as `refs/remotes/origin/origin/main`: `review_range` in
  `factory/engine.py` falls back to the commits of this run only, and `_default_refs` in
  `factory/progress.py` finds no default branch.
- `_newer_elsewhere(root, config, spec_id, branch)` in `factory/status.py` lists the other branches with
  `git for-each-ref`, with the full name, the short name, the commit and the symref of each. It keeps
  each branch's state under its short name, and prints those names in its message, "... is on another
  branch: <names>".

**The check.** `.factory/guardrails.json` has the check `branch-names`, which names the rule `GIT-1`. It
was committed on this branch before the approval, because the factory never lets a build change that file.
It runs `git grep` over the tracked and the untracked files under `factory/` and `phiwer/`, code and
markdown, without the `tests` folders. It passes only when `git grep` exits with 1, which means that it
searched and found nothing. It fails now on three lines: the two uses above, and a line in
`phiwer/skills/wf-close/SKILL.md` that names the short form to warn against it.

**The checks of a build.** A `new` criterion may name a project check. That check then has to fail before
the build and pass after it.

Discovery this comes from: none

Earlier specs this builds on, with what each still says that matters here:
- WF-23 (`docs/specs/wf/wf-23-ticket-branch.v2.md`): a ticket's home is found by its branch name. Its close
  record has the origin of GIT-1. Still holds.

## Plan
The check is there and fails. One chunk makes it pass:

1. `default_branch` reads the full target of `refs/remotes/origin/HEAD` and removes the prefix
   `refs/remotes/origin/`.
2. `_newer_elsewhere` no longer asks git for the short name. It keeps the state of each branch under its full
   ref. Only for the message it takes the name from the ref, without its first two parts:
   `refs/heads/demo-2` gives `demo-2`, and `refs/remotes/origin/main` gives `origin/main`. When every short
   name is unambiguous, the message stays the same as today.
3. The warning in `/wf-close` says the same without the literal text that the check looks for.
4. Both functions get tests with a tag of the same name, and one for the ref edge case of each.

## Assumptions
- A1 [verified: `phiwer/scripts/run-guardrails.py`]: a build can never change `.factory/guardrails.json`
  (`_invalid_token`, `judge_paths`), and a chunk's checks are read from the commit it is built on, so the
  check that was committed before the approval is the one that runs.
- A2 [verified: `factory/against_repo.py`]: a `new` criterion may name a check of
  `.factory/guardrails.json` (`check_names`), and that check is then expected to fail before the build.
- A3 [verified: git 2.56.1, tried in a scratch repo]: with tags `main` and `origin/main`,
  `symbolic-ref` without the short option still prints `refs/remotes/origin/main`, while the short forms
  print `heads/main` and `remotes/origin/main`.
- A4 [verified: git 2.56.1, tried in a scratch repo]: `git grep` exits with 1 when nothing matches and with
  128 on an error, and searches a file that is not added yet only with `--untracked`.
- A5 [accepted]: `git grep` searches line by line, so a `symbolic-ref` call whose `--short` is on another
  line is not found. If wrong: nothing breaks; reviewers still judge GIT-1.

- A6 [accepted]: the build runs on Python 3.12 or later (3.14 here). There, `unittest` with a `-k` that matches
  no test fails, so the checks default-branch-tag and status-tag fail before the build. If wrong: the
  factory refuses to start the build, because a `new` check passes already.

## Decisions
- D1: a search of code and markdown over Python files only, because one of the two mistakes of WF-23 was in
  the markdown of `/wf-close`, which a session runs as commands.
- D2: the check committed before the approval over adding it after the build, because the build then shows
  that it fails on the mistake and passes on the fix, and nobody can forget it.
- D3: `git grep ...; [ $? -eq 1 ]` over `! git grep ...`, because the second also passes when `git grep`
  itself fails.
- D4: rewording the warning in `/wf-close` over an exemption for that file, because an exemption would also
  hide a real use there.
- D5: no new versions of the factory and the plugin over a patch release, because no skill needs this fix and
  an install from git already names its commit.

## Interfaces
- `default_branch(root)` in `factory/common.py` and `_newer_elsewhere(root, config, spec_id, branch)` in
  `factory/status.py` keep their signatures and what they return.
- Tests for `default_branch` go in `factory/tests/test_factory.py`, on `RepoCase`. Tests for the status go in
  `OtherBranchTest` in `factory/tests/test_status.py`. The new tests' names start with
  `test_same_named_tag_`, which the checks below select. That includes the tests for AC3 and AC9, which are
  about the same change but need no tag.

## Edge cases
- default: in every case that is not listed here, the result is the same as today
- `refs/remotes/origin/HEAD` points to a ref outside `refs/remotes/origin/`: `default_branch` goes on as if
  there were no `refs/remotes/origin/HEAD`, and tries `main` and `master`
- a local branch `origin/x` and the remote branch `refs/remotes/origin/x` both exist: they have the same name
  without the first two parts, but each keeps its own state, so neither hides a newer version on the other.
  When both have the newest state, the message lists `origin/x` once
- a branch name with a slash, such as `release/1`: it is kept whole, as today

## Impact
None: nothing is removed, renamed or redefined

## Out of scope
- Any change to `.factory/guardrails.json` or `CLAUDE.md`.
- Short commit hashes, such as `git rev-parse --short HEAD` in `factory/ticket.py`. They are not branch names.
- The short forms in the `tests` folders, which name them on purpose.
- Running this repo's guardrails in CI.
- A shared helper for ref names, or changes to `factory/ticket.py`, which reads full refs already.
- Marking WF-26 done in `ROADMAP.md`. That happens after the close.

## Stop if
- The check `branch-names` finds a line outside the three files of the chunk that are not tests.
- An existing test has to change to pass.

## Checks
- default-branch-tag: `python3 -m unittest discover -s factory/tests -p test_factory.py -k test_same_named_tag_`, timeout 120
- status-tag: `python3 -m unittest discover -s factory/tests -p test_status.py -k test_same_named_tag_`, timeout 120
- rule-coverage: `python3 phiwer/scripts/check-rule-coverage.py --rules CLAUDE.md --config .factory/guardrails.json | grep -E 'GIT-1.*branch-names'`, timeout 60

## Acceptance criteria
- AC1 [new: branch-names]: No file under `factory/` or `phiwer/`, outside the `tests` folders, shall contain
  a short form of a branch name that the check looks for.
- AC2 [new: default-branch-tag]: When `refs/remotes/origin/HEAD` points to `refs/remotes/origin/trunk` and a
  tag `origin/trunk` exists, `common.default_branch(root)` shall return `trunk`. The name `trunk` matters:
  with `main`, the fallback could hide the mistake.
- AC3 [new: default-branch-tag]: When `refs/remotes/origin/HEAD` points to `refs/heads/demo-1` and the
  branch `main` exists, `common.default_branch(root)` shall return `main`.
- AC4 [new: status-tag]: When version 2 of DEMO-2 is on the branch `demo-2-v2` and at `origin/demo-2-v2`, and
  the tags `demo-2-v2` and `origin/demo-2-v2` exist, `factory status DEMO-2` on the branch `demo-2` shall
  print ` is on another branch: demo-2-v2, origin/demo-2-v2`.
- AC9 [new: status-tag]: When version 2 of DEMO-2 is on the local branch `origin/x`, and `refs/remotes/origin/x`
  has version 1 only, `factory status DEMO-2` on the branch `demo-2` shall print
  ` is on another branch: origin/x`, followed by the end of the line. When both have version 2, it shall print
  the same.
- AC5 [unchanged: factory-tests]: every existing factory test shall still pass, without a change to it.
- AC6 [unchanged: script-tests]: every script test shall still pass.
- AC7 [unchanged: rule-coverage]: the rule coverage shall list GIT-1 as enforced by `branch-names`.
- AC8 [manual]: A person reads the clean-up step in `phiwer/skills/wf-close/SKILL.md`. It still lists the
  branches with `%(refname:lstrip=2)`, and still says why git's short form is wrong there: it prints
  `heads/<name>` when a tag has the same name.

## Chunks

### Chunk 1: Read the last two branch names from their full refs
- covers: AC1, AC2, AC3, AC4, AC8, AC9
- change `factory/common.py`: `default_branch`, as in the Plan and Edge cases
- change `factory/status.py`: `_newer_elsewhere`, as in the Plan
- change `phiwer/skills/wf-close/SKILL.md`: in "Step 13: Clean up", item 2, only the words in parentheses
  after the `git for-each-ref` command
- change `factory/tests/test_factory.py`: the tests for AC2 and AC3
- change `factory/tests/test_status.py`: the tests for AC4 and AC9

## Alternatives
### Search the Python files only
The roadmap proposed this. It needs no change to a skill. It lost because it would have missed one of the two
mistakes that led to the rule. The user chose the wider search.

### Add the check after the build
The spec would carry a copy of the command as its own check, and a person would add the real one before the
close. The branch would then never have a failing project check. It lost because the last step can be
forgotten, and the copy can differ from the real check. The user chose to commit it first.

### A unit test that searches the files
A test in `factory/tests` would also run in CI, on three systems. It lost because the rule coverage only
reads `.factory/guardrails.json`, so GIT-1 would still be listed as prose only.

## Decisions log
- 2026-12-25, user: the tier is medium (confirmed in the session before this one).
- 2026-12-25, Claude: tried the short forms and the roadmap's proposed command in a scratch repo. The
  command also passes on an error of `git grep` and skips files that are not added; the check does neither.
- 2026-12-25, user: the check searches code and skills, and is committed before the approval.
- 2026-12-25, Claude: goldfish round 1 found one gap, two branches that get the same name in the status
  (now an edge case and AC9), and two small ones, the Python version (A6) and the test names (Interfaces).
- 2026-12-25, Claude: goldfish round 2 was clean. It corrected one sentence under Context.
- 2026-12-25, user: agreed to the problem and the design, and accepted A5 and A6.

## Open questions
None
