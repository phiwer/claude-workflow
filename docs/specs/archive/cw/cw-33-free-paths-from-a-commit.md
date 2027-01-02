---
title: The commit gate takes its free paths from a commit
ticket: CW-33
status: built
superseded-by:
tier: medium
implementer: opus
implementer_effort: medium
unread: Decision (Downside), Interfaces and details, chunk 3
---

# The commit gate takes its free paths from a commit

## Intent
- **Who and what:** Developers rely on the commit gate to let only checked work of Claude into a commit. There are three ways around it: a
  local file that git ignores can exempt any folder, a commit of only the roadmap can claim to be a chunk, which then counts as built, and files
  in the workflow's temp folders are never judged.
- **Why now:** an analysis on 2027-01-01 found them, and this repo will soon build with its own guardrails (CW-42).
- **Outcome:** all three are refused, and the usual commits of a spec or the roadmap still need no pass.

## Decision
A **free path** may be committed without a pass of the guardrails. The list moves from `project-config.json` to a new key `freePaths` in
`.claude/guardrails.json`, read from `HEAD`. Outside a merge, only the user can commit that file. Without the key, only the default spec folder is free.

In a commit whose message has a `Workflow:` line, no file is free: it needs the pass of that chunk over every changed file, and takes all of them.

A commit that takes a file under `.claude/workflow/` or `.claude/worktrees/` is refused, since no run judges these.

- **Placement:** extend `commit_gate.py` and `run-guardrails.py`
- **Responsibility:** the runner says which files need a pass and records it; the gate compares a commit with that record.
- **Because:** both do this already; only the source of the list and the files that count change.
- **Downside:** a project with another spec folder or a roadmap has to add `freePaths` by hand, and open branches need that commit too. Until then those commits need a pass, and next to
  the unfinished code of a stopped chunk its spec can't be committed at all.
- **Public interfaces:** `guardrails.json` gets the optional key `freePaths`, which `/wf-init` writes in a new file. `specDir` and `roadmapFile`
  no longer exempt anything.
- **Expected sizes:** 1 to 5 globs; up to a few hundred changed files, hashed twice instead of once.
- **Decided by:** Philip, 2027-01-01

`/wf-init` always writes `freePaths`, also when the spec folder is the default: the list replaces the default, and a roadmap added later would
else drop the specs. A build whose spec folder is not free asks the user to add it to `freePaths` and to commit that in its branch
(`guardrails-build.md`).

### Alternatives
- Only the default folder, without a key: lost because every roadmap commit would need a pass.
- Commit `project-config.json`: lost because it also holds settings of one machine.
- Let a `Workflow:` line go on when every File cell of the chunk is free: lost because the gate would have to parse the spec, and still not
  know that the chunk was checked.
- Fall back to `project-config.json` without the key: lost because it keeps the hole open.

### C1 System context
The plugin reads which files need no pass from what the developer committed.

```mermaid
---
title: "C1 System context: free paths"
config:
  flowchart:
    wrappingWidth: 360
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Dev(["<b>Developer</b><br/>[Person]<br/>Agrees on the checks,<br/>and on what needs none"]):::unchanged
  Claude["<b>Claude Code</b><br/>[External system]<br/>Writes code and makes commits"]:::unchanged
  Plugin["<b>phiwer plugin</b><br/>[System]<br/>Workflow with guardrails<br/>and a commit gate"]:::changed
  Repo["<b>Git repository</b><br/>[External system]<br/>Holds the code, its history<br/>and the guardrails config"]:::unchanged

  Dev -->|asks for work| Claude
  Dev -->|commits the guardrails<br/>config, with the paths<br/>that need no check| Repo
  Claude -->|each git command,<br/>before it runs| Plugin
  Plugin -->|goes on, refused with<br/>a reason, or ask the user| Claude
  Plugin -->|reads which paths<br/>need no check| Repo
  Claude -->|commits what passed| Repo

  subgraph Legend
    direction LR
    L2[Changed]:::changed
    L3[Unchanged]:::unchanged
    L2 ~~~ L3
  end
  Legend ~~~ Dev
```

### C2 Containers
The list moves to `guardrails.json`, and the pass record gets a second digest.

```mermaid
---
title: "C2 Containers: free paths"
config:
  flowchart:
    wrappingWidth: 360
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Claude["<b>Claude Code</b><br/>[External system]"]:::unchanged

  subgraph Plugin["phiwer plugin [System]"]
    Hooks["<b>hooks.json</b><br/>[Container: hook config]<br/>Starts the gate before<br/>each git command"]:::unchanged
    Instr["<b>Instructions</b><br/>[Container: Markdown]<br/>wf-init, wf-close, implementer.md,<br/>guardrails references"]:::changed
    Gate["<b>commit_gate.py</b><br/>[Container: Python script]<br/>Decides whether a commit<br/>of Claude may go on"]:::changed
    Specs["<b>ticket.py and close-check.py</b><br/>[Container: Python scripts]<br/>Find the specs of a ticket"]:::changed
    Runner["<b>run-guardrails.py</b><br/>[Container: Python script]<br/>Judges the files, runs the<br/>checks, records a pass"]:::changed
  end

  Record[("<b>Pass record</b><br/>[File in the git folder]<br/>Digest of the files that passed,<br/>now also of all changed files")]:::changed
  Guard[("<b>guardrails.json</b><br/>[File, committed]<br/>Checks, protected paths,<br/>and now freePaths")]:::changed
  Config[("<b>project-config.json</b><br/>[File, ignored by git]<br/>Where the specs are")]:::unchanged

  Claude -->|git command as JSON| Hooks
  Claude -->|reads| Instr
  Hooks -->|starts| Gate
  Gate -->|"exit 0, exit 2 with a reason, or ask"| Claude
  Gate -->|"imports: config, digests, free paths"| Runner
  Specs -->|"imports: spec_dir"| Runner
  Gate -->|reads| Record
  Runner -->|writes| Record
  Runner -->|reads from HEAD| Guard
  Runner -->|"reads specDir only,<br/>no longer what is free"| Config

  subgraph Legend
    direction LR
    L2[Changed]:::changed
    L3[Unchanged]:::unchanged
    L2 ~~~ L3
  end
  Legend ~~~ Claude
```

### C3 Components
One new check in the gate; the runner's config, digest and record change.

```mermaid
---
title: "C3 Components: the gate and the runner"
config:
  flowchart:
    wrappingWidth: 320
---
flowchart TB
  classDef new fill:#d4f4dd,stroke:#2e7d32,color:#000
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Hook["<b>Claude Code hook</b><br/>[External system]"]:::unchanged

  subgraph Gate["commit_gate.py [Container: Python script]"]
    Decision["<b>Decision</b><br/>[Component: judge]<br/>Order of the rules"]:::changed
    Reader["<b>Form reader</b><br/>[Component: read_form]<br/>The one accepted form"]:::unchanged
    Staging["<b>Staging check</b><br/>[Component: dry_run]<br/>What the commit takes<br/>and leaves out"]:::unchanged
    Temp["<b>Temp folder check</b><br/>[Component: function]<br/>Refuses files under .claude/workflow/<br/>and .claude/worktrees/"]:::new
    Message["<b>Message check</b><br/>[Component: message_lines, check_lines]<br/>Workflow: lines fit the pass"]:::unchanged
  end

  Tools["<b>ticket.py, close-check.py</b><br/>[Container: Python scripts]"]:::changed

  subgraph Runner["run-guardrails.py [Container: Python script]"]
    Digest["<b>Digest</b><br/>[Component: commit_state]<br/>Of the files that need a pass,<br/>or of all changed files"]:::changed
    Free["<b>Free rule</b><br/>[Component: is_free]<br/>Whether a file needs no pass"]:::changed
    Record["<b>Record</b><br/>[Component: make_record]<br/>What passed,<br/>for which chunk"]:::changed
    Config["<b>Config</b><br/>[Component: load_config]<br/>Reads guardrails.json from<br/>a commit, now with freePaths"]:::changed
    Spec["<b>Spec folder</b><br/>[Component: spec_dir, was free_paths]<br/>Only where the specs are"]:::changed
  end

  Pass[("<b>Pass record</b><br/>[File]")]:::changed
  Git["<b>Git</b><br/>[External system: CLI]"]:::unchanged
  Project[("<b>project-config.json</b><br/>[File]")]:::unchanged

  Decision -->|without a line:<br/>files that need a pass<br/>with a line: all| Digest
  Decision -->|reads| Pass
  Staging -->|dry run on a copy<br/>of the index| Git
  Record -->|both digests| Digest
  Record -->|writes| Pass
  Hook -->|git command as JSON| Decision
  Decision -->|command| Reader
  Decision -->|git add arguments,<br/>paths| Staging
  Decision -->|files it takes| Temp
  Decision -->|message| Message
  Decision -->|changed file| Free
  Free -->|freePaths| Config
  Config -->|guardrails.json in HEAD| Git
  Tools -->|where are the specs?| Spec
  Spec -->|specDir| Project

  subgraph Legend
    direction LR
    L1[New]:::new
    L2[Changed]:::changed
    L3[Unchanged]:::unchanged
    L1 ~~~ L2 ~~~ L3
  end
  Legend ~~~ Hook
```

## Acceptance criteria
In a repo with guardrails. "Goes on" is exit 0 without output, "refused" exit 2 with a reason. `LINE` is `Workflow: T-1 chunk 2`.

- AC1: With `{"specDir": "src"}` in `project-config.json` and `src/a.txt` changed without a pass, `git commit -m x -- src` is refused. Test: `test_commit_gate.py`
- AC2: With `"freePaths": ["specs/**", "ROADMAP.md"]`, `git commit -m x -- specs/a.md ROADMAP.md` goes on without a pass, also while `src/a.txt`
  has changed. One of `docs/specs/a.md` is refused. Test: `test_commit_gate.py`
- AC3: Without the key, `docs/specs/a.md` is free and `ROADMAP.md` is not. With `[]`, nothing is. Test: `test_commit_gate.py`
- AC4: A `freePaths` that is not in `HEAD` has no effect. Test: `test_commit_gate.py`
- AC5: A `freePaths` that is no list of strings: the runner exits 2, the gate refuses. Test: `test_run_guardrails.py`, `test_commit_gate.py`
- AC6: With `["**"]`, `.claude/guardrails.json` and a file under `protectedPaths`, `shrinkOnlyPaths` or `growOnlyPaths` still need a pass. Test: `test_commit_gate.py`
- AC7: A commit of only a free `ROADMAP.md` with `LINE` is refused without a pass, after one of change mode and after one of chunk 1. After
  one of chunk 2 it goes on, with and without paths after `--`. Test: `test_commit_gate.py`
- AC8: With `LINE`, it is refused when a free file changed after the pass, also when that pass was on a clean tree. Test: `test_commit_gate.py`
- AC9: After a pass of chunk 2 over `src/a.txt` and `ROADMAP.md`, a commit with `LINE` that leaves out either is refused and names it. Without
  `LINE`, `ROADMAP.md` may be left out. Test: `test_commit_gate.py`
- AC10: A commit that takes a new, changed or deleted file under `.claude/workflow/` or `.claude/worktrees/` is refused with its path, also
  after a pass and with `["**"]`. One that leaves it out is judged as before. Also when the file was staged by an earlier command. Test: `test_commit_gate.py`
- AC11: `/wf-init` shows `freePaths`, with the spec folder and the roadmap, in its guardrails question before it writes a new config, and names the line to edit when an existing one
  does not cover them. Test: `test_plugin.py`
- Default: judged as today.
- Unchanged: a commit during a merge goes on. `ticket.py` and `close-check.py` find specs under `specDir`.

## Scope
- **Out of scope:** which commands start the hook (CW-35), commits during a merge, which the gate still lets through (a limit in the docs), crashes of the runner (CW-34), a config for this repo (CW-42), more free folders by default.
- **Stop if:** a command in a skill is refused by the new rules and its file is not in the Chunks table.

## Interfaces and details
Discovery: `docs/discovery/workflow-analysis/2027-01-01-discovery.md` (rows 1 to 3 of its bugs). Earlier specs:
CW-4 (`docs/specs/archive/cw/cw-4-commit-gate.md`): changed: where free paths come from. CW-6
(`docs/specs/archive/cw/cw-6-implementers-commit.md`): changed: a chunk of only free files needs its pass too. CW-24
(`docs/specs/archive/cw/cw-24-commit-gate-allowlist.md`): changed: the order of the decision; the form stays.

### Interfaces
**Config.** `freePaths`: optional list of globs, matched by `glob_match` like the other path keys. Default `["docs/specs/**"]`.
`load_config` returns it, and `is_free` uses it in place of the two values of `free_paths`. `free_paths(root)` becomes
`spec_dir(root)`: the same lookup, for `ticket.py` and `close-check.py` only. `roadmapFile` is no longer read by a script.

**Record of a pass.** Next to `state`, the digest of the changed files that are not free, there is `all`, the digest of every changed file
(without the dropped prefixes). Both start with `HEAD`, and are made the same way. `state` is `null` when only free files changed. There is no record when
nothing changed. `version` stays 1. A record without `all`, from before the update, fits no `Workflow:` line.

```json
{"version": 1, "state": null, "all": "9f2c…", "mode": "chunk", "ask": [], "ticket": "T-1", "chunk": "2"}
```

**Order in `judge()`,** after the form is read and the dry run is made:
1. The commit takes a file under `DROPPED_PREFIXES`: refused.
2. Read the lines of the message. A file of `-F` that can't be read is now refused here, before the pass is looked at.
3. No line: as today, with `freePaths`.
4. A line: no file is free. Nothing changed: refused as today. The record's `all` differs from the files now: refused. A changed file is left
   out: refused. Then `check_lines` and the question, as today.

**Refusals.** The new one:
```
Commit refused: it would take files that no run of the guardrails judges:
  .claude/workflow/x.txt
Leave them out of git add. Staged before? git restore --staged -- <paths>
Only the user adds the folder to .gitignore, or commits such a file or its removal, outside Claude.
```
It names at most 10 files, as the refusal for left-out files does. The texts that say "the spec or the roadmap" say "files under `freePaths`" instead, and that
the user adds a missing folder or roadmap to `freePaths` in `.claude/guardrails.json` and commits it, in this branch too. They are left out for a commit with a `Workflow:` line, where naming the paths no longer helps.
With a `Workflow:` line and nothing changed, the refusal keeps "no changed file needs a pass" and the advice about the missing line, without the advice
to name free paths.

## Chunks
- **Impact:** `free_paths` is used in `commit_gate.py`, `run-guardrails.py`, `ticket.py`, `close-check.py` and `test_run_guardrails.py`: chunk 1. The sentence
  that a chunk of free files names them for the commit: `implementer.md` (chunk 2) and `guardrails.md` (chunk 3). `wf-design` names its paths and
  writes no `Workflow:` line, so it stays. The archived specs stay as history.

| Chunk | File | Change | For |
|-------|------|--------|-----|
| 1 | `phiwer/scripts/run-guardrails.py` | `freePaths` in `load_config`; `is_free` and `commit_state` use it; `free_paths` becomes `spec_dir` | AC1, AC2, AC3, AC4, AC5, AC6 |
| 1 | `phiwer/scripts/commit_gate.py` | take the free paths from the config of `HEAD`; the wording of the refusals | AC1, AC2, AC3, AC4, AC6 |
| 1 | `phiwer/scripts/ticket.py`, `phiwer/scripts/close-check.py` | call `spec_dir` | AC1 |
| 1 | `phiwer/scripts/tests/test_run_guardrails.py` | tests of the key; may change existing tests: those of `free_paths` test `spec_dir` | AC5 |
| 1 | `phiwer/scripts/tests/test_commit_gate.py` | tests of the key; may change existing tests: the set-up and the protected-file test give free paths in `project-config.json` | AC1, AC2, AC3, AC4, AC5, AC6 |
| 2 | `phiwer/scripts/run-guardrails.py` | `all` in the record, also when only free files changed | AC7, AC8 |
| 2 | `phiwer/scripts/commit_gate.py` | the order in `judge()`: temp folders first, and no free file with a `Workflow:` line | AC7, AC8, AC9, AC10 |
| 2 | `phiwer/scripts/tests/test_run_guardrails.py` | may change existing tests: those that compare the whole record, and the one without a record for free files | AC7 |
| 2 | `phiwer/scripts/tests/test_commit_gate.py` | tests for AC7 to AC10; may change existing tests: the one that lets a line go on with a free path, and the one for a tree with only a free file changed | AC7, AC8, AC9, AC10 |
| 2 | `phiwer/agents/implementer.md` | "Commit": remove the sentence about a chunk of only specs or the roadmap | AC7 |
| 3 | `phiwer/references/guardrails.md` | the key, the gate's rules on free paths, lines and temp folders, the record, and under "Limits" that a commit during a merge can change the config | AC2, AC7, AC10 |
| 3 | `phiwer/references/guardrails-setup.md` | `freePaths` under "Paths" and in "The file" | AC11 |
| 3 | `phiwer/references/guardrails-build.md` | "Every commit": what needs no pass is what `freePaths` names | AC2 |
| 3 | `phiwer/skills/wf-init/SKILL.md` | "5. Guardrails": show `freePaths` too; "Last message", and item 1 of "Later run": also name `freePaths` of an existing config that does not cover the spec folder or the roadmap | AC11 |
| 3 | `phiwer/skills/wf-design/references/small-ticket.md` | a roadmap that is not under `freePaths` is changed before the run in item 1; after recording a ledger that is not, item 1 runs once more | AC3 |
| 3 | `phiwer/skills/wf-close/SKILL.md` | Step 7: the close-out names only files under `freePaths`; every other file of it, the spec and the ledger too, goes in the second commit. None free: only that one | AC2 |
| 3 | `phiwer/scripts/tests/test_plugin.py` | tests for AC11; may change existing tests: those that quote a changed sentence | AC11 |
| 3 | `docs/guide/guardrails.md`, `docs/guide/guardrails-reference.md`, `docs/guide/configuration.md` | the key and its default, and what the gate refuses | AC2, AC7, AC10 |
| 3 | `docs/guide/upgrading.md` | "Coming from 7.8 or earlier": add `freePaths` for another spec folder or a roadmap, and merge that commit into open branches | AC3 |
| 3 | `phiwer/.claude-plugin/plugin.json` | the next minor version after the one on `main` (7.9.0 if that is 7.8.0) | AC11 |

Chunk notes: 2 needs 1, 3 needs 2. Each test of a refusal after a pass checks the reason, so that it can't be refused for another one.
Chunk 2 also leaves the advice to name free paths out of the refusals of a commit with a `Workflow:` line: chunk 1 kept it, since it still works
until the order in `judge()` changes.

### Chunk progress
- [x] Chunk 1: Free paths from the config in HEAD (attempts: 2)
- [x] Chunk 2: A Workflow line needs its pass, and temp folders are refused
- [x] Chunk 3: Setup, docs and version
- Build review: CLEAN after 1 pass(es) on 78ff519..8e36d56; `python3 -m unittest discover -s phiwer/scripts/tests` (435 tests, run per file in parallel) and `.github/check-version.py origin/main` green; main: merged 78ff519

## As-built

- Chunk 1: the refusal of a `Workflow:` line when no changed file needs a pass says "files under `freePaths`" but not that the user adds a
  missing folder, since a file that is not under the key needs a pass and never gets that text. Superseded by chunk 2, which took this advice out of that refusal.
- Chunk 2: `left_out_refusal` and the temp folder check share a helper, `paths_refusal`, so that both name at most 10 files in the same way.
- Chunk 2, not seen failing: `TempFolderTests.test_a_commit_that_leaves_it_out_is_judged_as_before` and
  `RecordTests.test_no_record_when_nothing_changed`: behaviour that stays as it is.
- Chunk 3: the tests also cover the close-out of `/wf-close` and the roadmap and ledger of a small ticket, because those instructions decide
  whether the gate refuses the commit.
- Chunk 2: for a `Workflow:` line with nothing changed, the refusal keeps "no changed file needs a pass" and the advice about the missing line,
  as "Refusals" says. The doc gave no full new text for it.
- Close: the code is as the C4 diagrams show, and every changed file is in the Chunks table.
- Close: the version is 7.10.0, not 7.9.0: CW-28 took 7.9.0 while this ticket was built. `main` was merged after the review, without
  conflicts; no reviewer read that merge.

### Retrospective
- **Gaps:** no chunk stopped, and the build review was CLEAN. The implementers found what the design had not said: what `/wf-init` writes
  when the spec folder is the default, what a build does when its spec folder is not free (both added to Decision), and the text of one
  refusal. Chunk 1 also had to keep an advice that only chunk 2 could take out. Chunk 1 needed 2 attempts.
- **Went well:** the three holes had been tried in a scratch repo before the design, and each criterion after a pass checks the reason of the
  refusal, so the tests can't pass for another one.
- Seen once: a design that changes a default, and does not say what the instructions do for a project that is not on the default.
