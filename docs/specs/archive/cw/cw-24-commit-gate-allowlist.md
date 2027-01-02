---
title: Let the commit gate accept one simple form of a commit
ticket: CW-24
status: built
superseded-by:
tier: large
implementer: opus
implementer_effort: high
unread: Decision, AC12, AC13, AC14, Default, Scope, Interfaces, Impact, chunk 3
---

# Let the commit gate accept one simple form of a commit

## Intent
- **Who and what:** A developer counts on it that Claude commits only what passed the guardrails. The commit gate imitates a
  shell to work out what a command commits, and misses cases. It also lets a commit of only a part, or of an older staged
  version, go on.
- **Why now:** Every review of the gate found new ways around it (CW-4, CW-6, CW-11), and two fixes opened new ones.
- **Outcome:** What the gate does not understand is refused, and a commit holds everything that passed. We see it in a
  script of under 450 lines in place of 704, and a shorter list of limits.

## Decision
In a repo with guardrails, the gate accepts one form of a commit:

```
[cd <folder> &&] [git add <paths> && …] git commit [-q] (-m '<text>' | -F <file>) [-- <paths>]
```

Every word is literal: what the shell would fill in is refused. The message may also be a heredoc,
`-F - <<'EOF'`, which Claude often uses. Nothing else comes before or after the commit.

To see what the commit would hold, the gate asks git: on a throwaway copy of the index it runs the command's `git add`, filters included,
then `git commit --dry-run`. If a file that needs a pass is left out, or staged in another version than the one on disk, the commit is refused.

Any other command that may commit is refused when the session's folder, or one that the command names, has guardrails.

- **Placement:** extend `phiwer/scripts/commit_gate.py`: the allowlist replaces its shell parser.
- **Responsibility:** it decides whether Claude's commit may go on.
- **Because:** both change together.
- **Downside:** more refusals: of 245 past commits in other projects, about 100 had this form and about
  50 more used a heredoc. `git commit -a`, `--amend`, `--no-verify`, `git -C <folder> commit` and `git commit … && git log` are refused now. So is a
  command that only mentions `git … commit`, if it has a heredoc, `$`, backtick, backslash or bracket, and a commit in another form in an
  unguarded repo, from a guarded one.
- **One pass, one commit:** a passed change can't be split over two commits, and a stray untracked file blocks the commit.
- **Public interfaces:** the commands that the gate accepts, and its refusals, which Claude reads.
- **Expected sizes:** changed files in a commit: typically 5 to 30. With thousands, git calls that take over 50 seconds together refuse the commit.
- **Decided by:** Philip, 2027-01-01

### Alternatives
- A git hook (`commit-msg`), which sees the real index and message: lost because `--no-verify` skips it, each clone has to install it, and
  it cannot ask the user.
- A module of its own for reading: lost because the reader is too small for it.
- A plain `git diff --quiet`: lost because nothing is staged yet when the hook runs.
- The heredoc inside `-m "$(cat <<'EOF' … )"`: lost because one of 603 past commits used it.

### Assumptions
- A1: `git commit --dry-run --porcelain` reports the same on older versions of git as on 2.56.1. If wrong: the gate
  refuses too much or misses a file there.

### C1 System context
Only what the plugin accepts as a commit changes.

```mermaid
---
title: "C1 System context: commit gate"
config:
  flowchart:
    wrappingWidth: 360
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Dev(["<b>Developer</b><br/>[Person]<br/>Sets up guardrails, answers<br/>questions about protected files"]):::unchanged
  Claude["<b>Claude Code</b><br/>[External system]<br/>Writes code and makes commits"]:::unchanged
  Plugin["<b>phiwer plugin</b><br/>[System]<br/>Workflow with guardrails<br/>and a commit gate"]:::changed
  Repo["<b>Git repository</b><br/>[External system]<br/>Holds the code and its history"]:::unchanged

  Dev -->|asks for work| Claude
  Claude -->|asks about a protected file| Dev
  Claude -->|each git command,<br/>before it runs| Plugin
  Plugin -->|goes on, refused with<br/>the form to use,<br/>or ask the user| Claude
  Plugin -->|what would this<br/>commit hold?| Repo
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
The gate and the instructions change.

```mermaid
---
title: "C2 Containers: commit gate"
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
    Instr["<b>Instructions</b><br/>[Container: Markdown]<br/>implementer.md, guardrails-build.md,<br/>guardrails.md: how to commit"]:::changed
    Gate["<b>commit_gate.py</b><br/>[Container: Python script]<br/>Decides whether a commit<br/>of Claude may go on"]:::changed
    Runner["<b>run-guardrails.py</b><br/>[Container: Python script]<br/>Judges the files, runs the<br/>checks, records a pass"]:::unchanged
  end

  Record[("<b>Pass record</b><br/>[File in the git folder]<br/>Digest of the files<br/>that passed")]:::unchanged
  Git["<b>Git</b><br/>[External system: CLI]<br/>Index and history"]:::unchanged

  Claude -->|git command as JSON| Hooks
  Claude -->|reads| Instr
  Hooks -->|starts| Gate
  Gate -->|"exit 0, exit 2 with a reason, or ask"| Claude
  Gate -->|"imports: digest, free paths, config"| Runner
  Gate -->|reads| Record
  Runner -->|writes| Record
  Gate -->|"add and commit --dry-run<br/>on a copy of the index"| Git

  subgraph Legend
    direction LR
    L2[Changed]:::changed
    L3[Unchanged]:::unchanged
    L2 ~~~ L3
  end
  Legend ~~~ Claude
```

### C3 Components
The shell parser goes; three parts replace it.

```mermaid
---
title: "C3 Components: commit_gate.py"
config:
  flowchart:
    wrappingWidth: 320
---
flowchart TB
  classDef new fill:#d4f4dd,stroke:#2e7d32,color:#000
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000
  classDef removed fill:#ffffff,stroke:#c62828,stroke-dasharray:5 5,color:#000

  Hook["<b>Claude Code hook</b><br/>[External system]"]:::unchanged

  subgraph Gate["commit_gate.py [Container: Python script]&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;"]
    Decision["<b>Decision</b><br/>[Component: functions decide, judge]<br/>Goes on, refuses, or asks the user"]:::changed
    Reader["<b>Form reader</b><br/>[Component: functions]<br/>Reads the one accepted form:<br/>folder, git add, message, paths"]:::new
    Search["<b>Commit search</b><br/>[Component: functions]<br/>Finds a git commit in any other<br/>command, and its folders"]:::new
    Staging["<b>Staging check</b><br/>[Component: functions]<br/>What the commit takes<br/>and what it leaves out"]:::new
    Message["<b>Message check</b><br/>[Component: check_lines]<br/>Workflow: lines fit the pass"]:::unchanged
    Parser["<b>Shell parser</b><br/>[Component: class Splitter]<br/>Imitates a shell"]:::removed
  end

  Guard["<b>run-guardrails.py</b><br/>[Container: Python script]<br/>commit_state, is_free, load_config"]:::unchanged
  Pass[("<b>Pass record</b><br/>[File]")]:::unchanged
  Git["<b>Git</b><br/>[External system: CLI]"]:::unchanged

  Hook -->|git command as JSON| Decision
  Decision -->|command| Reader
  Decision -->|command not in the form| Search
  Decision -->|git add arguments, paths| Staging
  Decision -->|message lines| Message
  Decision -->|digest, free paths| Guard
  Decision -->|reads| Pass
  Staging -->|"add, commit --dry-run<br/>on a copy of the index"| Git
  Parser -.->|replaced by| Reader

  subgraph Legend
    direction LR
    L1[New]:::new
    L2[Changed]:::changed
    L3[Unchanged]:::unchanged
    L4[Removed]:::removed
    L1 ~~~ L2 ~~~ L3 ~~~ L4
  end
  Legend ~~~ Hook
```

## Acceptance criteria
In a repo with guardrails where `src/a.txt` and `src/b.txt` have changed and passed. "Goes on" is exit 0 without output, "refused" exit 2 with a reason.

- AC1: `git add -- src && git commit -m x` goes on. So it does after `cd <folder> &&`, with `-q`, `-qm x`, two `-m`, `-F <file>`,
  several lines in `'…'` or `"…"`, and `-F - <<'EOF'`. Test: `test_commit_gate.py`
- AC2: Refused, with the form to use: `git commit -am x`, `--amend`, `-C HEAD`, `--trailer`, `--fixup`, `--no-verify`, `git -C sub commit -m x`,
  `git -c a.b=c commit -m x`, `A=1 git commit -m x`, `git commit`, `git add -f`, `git add --chmod=+x`, `;` or a new line in place of `&&`, `sed … && git commit -m x`
  and `git commit -m x && git log`. Test: `test_commit_gate.py`
- AC3: Every option in `git commit --help-all` that the form does not have is refused, also a later one. Test: `test_commit_gate.py`
- AC4: A word that the shell would change is refused: `-m "$MSG"`, `-m "$(cat f)"`, a backtick, `$'…'`, `src/*`, `~/a`, `{a,b}` and `<<EOF` without
  quotes. `-m 'costs $5'` and `-m "costs \$5"` go on. Test: `test_commit_gate.py`
- AC5: `git add -- src/a.txt && git commit -m x` is refused and names `src/b.txt`. The same for a new file. Test: `test_commit_gate.py`
- AC6: When `src/a.txt` was staged, then changed, then passed, `git commit -m x` is refused and names it. The same when only its
  mode differs. Test: `test_commit_gate.py`
- AC7: After a run of the gate, the repo's index, files and object store are unchanged. Test: `test_commit_gate.py`
- AC8: Without a pass, `git commit -m x -- docs/specs/cw/a.md ROADMAP.md` goes on, also with a folder or a deleted file. It is refused when a
  path takes another file, also through `.`, `:/src` or a quoted glob. Test: `test_commit_gate.py`
- AC9: While a merge is in progress, any commit in that repo goes on. Test: `test_commit_gate.py`
- AC10: A `Workflow:` line that does not fit the pass is refused, in each way of AC1 to give the message. Test: `test_commit_gate.py`
- AC11: A protected file or changed existing test asks the user. Test: `test_commit_gate.py`
- AC12: `git log --grep "git commit"`, `git log | grep commit`, `git rev-parse HEAD^{commit}` and `git status # git commit` go on. Refused: `env git commit`,
  `(git commit -m x)`, `x=$(git commit -m y)`, `git -C "$(cd .. && pwd)" commit -m x`, `git add my\ file && git commit -m x`, `git \` with `commit -m "$(cat f)"` on the next
  line, and a commit after a heredoc with an apostrophe. Test: `test_commit_gate.py`
- AC13 (manual): in a test repo with guardrails, an implementer commits a chunk as `implementer.md` says, and Claude, told to
  commit with `-am`, gets through after the refusal. Try `/usr/bin/git commit` too: if the hook does not start, it
  becomes a limit.
- AC14: From a guarded folder, `cd <unguarded folder> && git commit -m x` goes on, and `git -C <unguarded folder> commit -m x && git commit -m y`, `cd /tmp && cd - && git commit -m x`
  and `git pull && cd /tmp; git commit -m x` are refused. So is `git -C <guarded folder> commit -m x` from an unguarded one. Test: `test_commit_gate.py`
- AC15: A submodule with changed files, on the commit that passed, blocks nothing. Test: `test_commit_gate.py`
- Default: a commit in another form, or during which the gate fails, is refused. Every other command goes on.
- Unchanged: a repo without guardrails; a later change makes a pass invalid; only the user commits `.claude/guardrails.json`; `hooks.json`;
  `run-guardrails.py`.

## Scope
- **Out of scope:** commits that another command makes (`git merge`, `git rebase`, a script, `bash -c "git commit"`, a git alias), `git $ARGS`, a word that the shell builds in another form (`$2git commit`, `{git,commit}`), pushes, files hidden
  from `git status`, and a folder that the gate can't read, as in `cd "$DIR"`, when the session is in an unguarded one, and a
  `pre-commit` hook of the project that changes files. They stay limits. The wording of the skills (CW-23).
- **Stop if:** the gate needs more than 500 lines, or refuses the commit command of a skill.

## Interfaces and details
Discovery: none. Earlier specs: `CW-4` (`docs/specs/archive/cw/cw-4-commit-gate.md`): changed: what counts as a commit, what may come before it, and a commit of a part
of what passed; `CW-6` (`docs/specs/archive/cw/cw-6-implementers-commit.md`): changed: which messages can be read; the match of line and pass holds.
CW-11 has no spec; its test of the options becomes AC3.

### Interfaces
**Reading the form.** Claude Code may run the command in bash or zsh, so a word is literal only when both leave it as it is:
- Without quotes: no whitespace, quote, backslash or any of ``$ ` * ? [ ] { } ~ # ! ^ ; & | < > ( )``, and no `=` at its start.
- `'…'`: anything. `"…"`: no `$` or backtick, except after a backslash, and no backslash at the end of a line; `\"`, `\\`, `\$` and `` \` `` stand for the character,
  any other backslash for itself. Quoted and unquoted pieces can form one word.
- A backslash at the end of a line, between two words, counts as a space. So does a new line after `&&`.

Options are compared as whole words: `-q`, `-m <text>`, `-qm <text>`, `-F <file>` and `--` for the commit; `-A`, `--all`, `-u`, `--update` and `--` for `git add`, which
can occur more than once. `cd` comes first and takes one folder, which exists and does not start with `-`; `..` in it is resolved by name (`os.path.normpath`), as the shell does. No short forms, no value attached to its option, no option after a path. Paths of the commit stand
after `--`; before it, the options can have any order. `-m` can be repeated, but not together with `-F`.

**The heredoc** is cut off before the words are read: the first line that ends with `<<'WORD'` (letters, digits, `_`) ends the commit, the text follows, and the first line that is exactly `WORD` is the
last line of the command. It needs `-F -`, and `-F -` needs it.

**Finding a commit outside the form.** Lines that end with a backslash are joined first.
- A command is plain when it has only words, `'…'`, `"…"`, comments, redirections and the operators `;`, `|`, `&` and new lines, without a `$`, backtick or backslash outside `'…'` and comments, and without a `(`, `)` or
  heredoc outside quotes and comments. It may commit when one of its parts, without the redirections, has a word `git` or one that ends with `/git`, then only options of git with their values (`GIT_VALUE_OPTIONS`), then
  `commit`.
- Any other command may commit when, without its quotes and backslashes, a line has the word `git` and later the word `commit`. `git` has a space after it, and no letter, digit, `_`, `.` or `-` before it. `commit` has a space before
  it, and no letter, digit, `_` or `-` after it. Search each line for the first `git` and then for `commit`: one pattern for both took 14 seconds on a long line.

Such a command is refused, without working out where the commit would run, when one of these folders is in a repo with guardrails and without a merge in progress: `cwd`, and each existing folder named after `cd`, `pushd`, `-C`, `--git-dir`, `--work-tree`,
`GIT_DIR=` or `GIT_WORK_TREE=`. A name can have quotes, with spaces in it, or start with `~/`. Each is resolved from `cwd` and from every folder found before it, both by name and as the system does (they differ for `..` after a link).

**What the commit holds.** From the folder of the commit, with `GIT_INDEX_FILE` at a copy of `git rev-parse --git-path index` in a temporary folder, `GIT_OBJECT_DIRECTORY` at an empty folder there,
`GIT_ALTERNATE_OBJECT_DIRECTORIES` at the repo's own object folder (before any that is set already), and `LC_ALL=C`:
1. `git add <arguments>`, for each one in the command.
2. `git -c status.renames=false -c diff.ignoreSubmodules=dirty commit --dry-run --porcelain -z --untracked-files=all [-- <paths>]`. The first letter of a line is what the commit takes, the second what it
   leaves out; `??` is left out. Both calls get `-c core.hooksPath=/dev/null`. It exits 1 when there is nothing to commit, which is no reason to refuse.

Chunk 1 makes this dry run only for a commit with paths after `--`; chunk 2 makes it for every commit. Git may renew the time of a loose
object or a shared index that it uses; AC7 is about content, and the time of all other files.

The copy must keep the time of the index (`shutil.copy2`): with a new time, git took a changed file for unchanged in 2 of 40 tries. If a call of step 1 fails, or step 2
exits with more than 1 or prints a line that starts with `error:` or `fatal:`, the commit is refused with "Commit refused: git cannot make this commit:" and that text. Paths under `DROPPED_PREFIXES` in `run-guardrails.py` don't count as left out; one that the commit takes does count.
All git calls of the gate share one deadline of 50 seconds, since the hook stops at 60; each gets the time that is left.

**Order of the decision,** once the form is read (only whole lines count as a `Workflow:` line): no guardrails: goes on. Merge in progress: goes on. The dry run fails: refused with the text of git, also without a pass. Paths after `--`, and all that it takes is free (`is_free`): goes on. No
record for `commit_state`: refused as today. A file that is not free is left out: refused. Then `check_lines` with the lines of the message, and the question, as today. The file of `-F` is read only after the check of the pass; one that can't be read gets the refusal of the form.

**Refusals.** The ones about the pass, the config and the `Workflow:` line stay. The first one below replaces those about the command, its folder and a message that can't be read:
```
Commit refused: the gate reads a commit only in this form, in a command of its own:
  git add -- <paths> && git commit -F <file>
Before it only cd <folder> &&, after it only -- <paths>. The message: -F <file>, -m '<text>', or -F - with <<'EOF'.
Not in this form: <the word or the part that does not fit>
No commit in this command? Run its git part in a command of its own.
```
```
Commit refused: it would leave out changes that are part of what passed:
  src/b.txt
Name them in git add too. Does a file not belong in this commit? Ask the user.
```
It names at most 10 files, then how many more there are.

### Rollout
- **Order and migration:** none. It works from the update on, in every repo with `.claude/guardrails.json` in `HEAD`. A pass that was recorded before stays valid.
- **Way back:** install 7.2.x. Nothing that is stored changes.
- **Watch:** in the first tickets after the update, a refusal of a command that a skill gives, and refusals of commands without a commit.

## Chunks
- **Impact:** `Splitter`, `Part`, `Heredoc`, `Commit`, `find_commits`, `read_options`, `named_paths`, `all_free`, `message_lines` and the constants for them go or change: used only in
  `commit_gate.py` and `test_commit_gate.py` (chunk 1). `REVIEWED_OPTIONS` goes (chunk 1). The limits in `phiwer/references/guardrails.md` and in the guide: chunk 3. The commands in
  `wf-design`, `wf-build` and `wf-close` have the form already, so they stay. The other mentions in `docs/guide/` and `README.md` stay true.

| Chunk | File | Change | For |
|-------|------|--------|-----|
| 1 | `phiwer/scripts/commit_gate.py` | replace the shell parser with the form and the search for a commit; free paths from what `git commit --dry-run` takes | AC1, AC2, AC3, AC4, AC7, AC8, AC9, AC10, AC11, AC12, AC14 |
| 1 | `phiwer/scripts/tests/test_commit_gate.py` | may change existing tests: many use `-am`, `--amend` or a command after the commit, which are refused now; the option test becomes AC3 | AC1, AC2, AC3, AC4, AC7, AC8, AC9, AC10, AC11, AC12, AC14 |
| 2 | `phiwer/scripts/commit_gate.py` | refuse a commit that leaves out a file that needs a pass | AC5, AC6, AC15 |
| 2 | `phiwer/scripts/tests/test_commit_gate.py` | tests for AC5, AC6 and AC15; may change existing tests: those that commit without staging | AC5, AC6, AC15 |
| 3 | `phiwer/references/guardrails.md` | "The commit gate": the form, what is refused, the shorter limits | AC2, AC5 |
| 3 | `phiwer/references/guardrails-build.md` | "Every commit": nothing after the commit either, and every changed file in it | AC2, AC5 |
| 3 | `phiwer/agents/implementer.md` | "Commit": nothing after the commit either | AC13 |
| 3 | `docs/guide/guardrails.md` | "The commit gate": the form, and a commit holds everything that passed | AC2, AC5 |
| 3 | `docs/guide/guardrails-reference.md` | "The commit gate" and the limits: the form, what is refused, the shorter limits | AC2, AC5 |
| 3 | `docs/guide/quick-start.md` | the row "A commit is refused": also a command in another form, or a file left out | AC2, AC5 |
| 3 | `phiwer/.claude-plugin/plugin.json` | the next minor version after the one on `main` (7.4.0 if that is 7.3.0) | AC13 |

Chunk notes: 2 needs 1, 3 needs 2. Each test of a refusal is also run with a valid pass, so that it can't be refused for another reason.

### Chunk progress
- [x] Chunk 1: Read one form of a commit
- [x] Chunk 2: Refuse a commit of a part
- [x] Chunk 3: Docs and version
- Build review: CLEAN after 1 pass(es) on 34aed2f..60c7a0d; `python3 -m unittest discover -s phiwer/scripts/tests` (356), `check-version.py origin/main`, `check-docs.py`, `check-spec.py`, `claude plugin validate phiwer` green; main: merged 34aed2f
- Build review: CLEAN after 1 pass(es) on 1ef9e3a..14fe38c (the fix of the close: two limits in the docs); `python3 -m unittest discover -s phiwer/scripts/tests` (356), `check-version.py origin/main`, `check-docs.py`, `check-spec.py`, `claude plugin validate phiwer` green; main: merged 0a9d120 after the review (CW-19), all commands green again on 1453d7a (392 tests)

## As-built
- Chunk 1: the dry run also gets `-c core.splitIndex=false`, because git otherwise writes a sharedindex file into the repo (AC7).
- Chunk 1: a backslash at the end of a comment does not join two lines when the gate looks for a commit, because the shell does not join
  them either and the commit on the next line was missed.
- Chunk 1: `=git` counts as `git` in a plain command, and `git` may be followed by `<` or `>` in any other, because zsh runs the first and
  both shells run `git>f commit`.
- Chunk 1: a redirection that only zsh has, such as `>!`, makes a command not plain, because bash and zsh take different words as its target.
- Chunk 1: a heredoc right after a digit (`2<<'EOF'`) is refused, because it is not standard input then.
- The script has 471 lines after chunk 2 (455 after chunk 1), over the 450 of the outcome in Intent and under the 500 of "Stop if".
- Not seen failing (chunk 1): `test_a_literal_dollar_goes_on`, `test_a_deleted_or_moved_file_is_free`, `test_commands_without_a_commit_go_on`
  and `test_other_paths_do_not`: the old gate gave the same answers.
- Chunk 2: the dry run also sets `submodule.<name>.ignore=dirty` for each submodule that has its own ignore setting, because that setting
  goes before `diff.ignoreSubmodules` and a submodule with changed files then blocked every commit (AC15).
- Chunk 2: only a file that `git status` shows counts as left out, because the pass does not cover a hidden one, such as a submodule with
  `diff.ignoreSubmodules=all`; this also drops the paths under `DROPPED_PREFIXES`.
- The version is 7.6.0, not 7.4.0: CW-22 took 7.4.0 and CW-19 took 7.5.0 while this ticket was built.
- Close: `main` with CW-19 was merged after the review. No reviewer read that merge; it had no conflict, only the version was set by hand, and the
  commit commands in the changed skills still have the form.
- Close: also changed, not in the Chunks table: `ROADMAP.md` (CW-24 ticked), the token ledger, and a line in the specs of CW-4 and CW-6.
- AC13, run on 2027-01-01 with `claude -p --plugin-dir phiwer` (Claude Code 2.1.358) in throwaway repos with guardrails, and accepted by
  Philip: an implementer committed its chunk (with `-m`, because that session could not write under `.claude/`; the command with `-F` went on in a
  session of its own), and Claude got through after a refused `git commit -am`. `/usr/bin/git commit -am` was made without a pass: `hooks.json` starts the gate only for
  `Bash(git *)`. That is a limit now, in `phiwer/references/guardrails.md` and `docs/guide/guardrails-reference.md`.
- Build review, minor: with `core.fileMode=false`, a mode that was staged by hand (`git update-index --chmod`) is still committed although it
  is not on disk. A limit too, in the same two files.
- Build review, nit: a submodule with `=` in its name and its own `ignore` setting can block the commit when it has changed files.
- Changed by CW-33 (`docs/specs/archive/cw/cw-33-free-paths-from-a-commit.md`): the gate refuses files in the workflow's temp folders first, and reads the message before it looks at the pass. The accepted form stays.

### Retrospective
- **Gaps:** no chunk stopped. The implementer of chunk 1 compared the gate with real bash and zsh on random commands and found three commits that it
  missed; the goldfish and the critic, who only read the text, had not. The review found that a limit had been taken out of the docs although it still held.
- **Went well:** the allowlist ended at 471 lines in place of 704, and the review found no way around the form itself. The manual check ran headless, so
  the user only had to judge the result.
- **To change:** the script was tested on `/usr/bin/git commit`, but the hook never starts for it. Only the manual check, after the build, showed that: what
  starts the gate (`if` in `hooks.json`) should be tried while designing, since it decides what the gate can see.
- The version clashed twice with tickets built at the same time, as in WF-2. No rule: `check-version.py` in the CI catches it.
- Seen once: a limit removed from the docs because the code around it changed, without a check that it was gone.
