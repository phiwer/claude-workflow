# claude-workflow

A way to build software with Claude Code, where you decide, an LLM designs and writes the code, and plain
software checks every step.

## TL;DR

A person decides, software does what has to be the same every time, and an LLM does what needs judgment.
One ticket takes four commands:

```bash
factory design DEMO-1 add slugify   # design it with Claude; you agree to a spec
factory approve DEMO-1              # run its checks and approve it
factory build DEMO-1                # Claude writes the code, the checks judge it
factory close DEMO-1                # go through the result, then merge
```

You set up a project once: [Set up a project](#set-up-a-project). Then follow one ticket from start to merge:
[Build a feature](#build-a-feature).

## Who does what

![Three lanes, Human, Software and LLM, across six stages from start to merge](docs/who-does-what.svg)

- **Start.** You describe the change. The software makes the ticket's branch and opens the design session,
  because the same ticket has to get the same branch every time.
- **Design.** The LLM proposes a design, writes it down as a spec and has a fresh reader test it, because
  that takes judgment. You argue with it and decide, because it is your change. The software validates
  the spec, because its format has one right answer.
- **Approve.** You approve the spec. The software first runs its checks, then records the approval in a
  commit, because a check has to give the same answer to everyone.
- **Build.** The LLM writes the code, one chunk at a time, and then reviews the result. The software checks
  the files and runs the tests after each chunk, and commits only what passed, because that verdict must not
  depend on a mood. You come in only if the build stops.
- **Close.** The LLM goes through the review's findings and the manual criteria with you, and writes the
  close record. You judge them, because only a person can say whether it is what you wanted. The software
  checks the record and commits it.
- **Merge.** You merge the branch, because what goes into your main branch is your decision.

The build in detail: [What the steps pass on](factory/README.md#what-the-steps-pass-on). The idea comes from
Dave Rensin's [Elephant-Goldfish model](https://drensin.medium.com/elephants-goldfish-and-the-new-golden-age-of-software-engineering-c33641a48874).

## Set up a project

1. **Install** the factory, the `factory` command, with [uv](https://docs.astral.sh/uv/) (run
   `uv tool update-shell` if uv warns about the `PATH`). It needs git, and Python 3.10 or newer.

   ```bash
   uv tool install git+https://github.com/phiwer/claude-workflow
   ```

   Then the plugin, with the skills, in Claude Code. To update later, see [Upgrading](docs/upgrading.md).

   ```
   /plugin marketplace add phiwer/claude-workflow
   /plugin install phiwer@phiwer
   /reload-plugins
   ```

2. **Write `.factory/guardrails.json`.** A guardrail is a check that software runs, with a pass or fail
   that is the same every time: a command such as your tests, or a rule about which files a build may
   change. Start with one check, the project's test command, and `testPaths`, the files that hold tests:

   ```json
   {
     "version": 1,
     "checks": [{"id": "tests", "run": "python3 -m unittest discover -s tests"}],
     "testPaths": ["tests/**"]
   }
   ```

   The factory runs the checks when you approve a spec, after each chunk of a build, and at its end; one that passed
   runs again only once a file it checks has changed. With `testPaths` it can also prove that a new test fails without
   the new code. A project without a test command starts with `{"version": 1, "checks": []}`.

3. **Have git ignore** `.claude/workflow/`, where the skills keep their notes, and what your commands
   write, such as `__pycache__/`. A check that leaves a file that git does not ignore is refused, because
   the factory could not tell it from the build's own work.

   ```gitignore
   .claude/workflow/
   __pycache__/
   ```

4. **Commit both files.** The factory reads the guardrails from the last commit, not from your edits, and
   it starts a ticket only in a clean tree.

   ```bash
   git add .factory/guardrails.json .gitignore
   git commit -m "Set up the factory"
   ```

In an existing project, `/phiwer:wf-init` can propose the checks for you, and project agents too.

## Build a feature

The example is a small Python repo with `textkit.py`, which has a function `shout`, and
`tests/test_shout.py`, which tests it. The ticket is `DEMO-1`, "Add slugify". Every default stays as it is.
In the samples below, the wording is the factory's, while times, costs, commit ids and folders are examples.

**1. Design.** Describe the change. The factory switches your checkout to a new branch `demo-1`, so commit or
put away your changes first. It says so:

```
$ factory design DEMO-1 add slugify, which makes an address from a title
Switched /home/you/textkit from main to a new branch demo-1 at d3fafba
```

Then a Claude Code session opens. It proposes a tier, how much ceremony the ticket needs; confirm medium.
It asks you questions, reads the code, proposes a design, and asks whether you agree. The result is a
**spec**: a Markdown file, here `docs/specs/demo/demo-1-slugify.v1.md`, with the plan, the files that the
build may change, and the criteria. A **criterion** is one thing the result must do, with the check that
shows it, such as `AC1 [new: slug-tests]: When the title is Hello, World!, slugify shall return
hello-world`. A **chunk** is one part of the build, with its own files; this spec has one. End the session
when you have agreed.

**2. Approve.** The factory shows what the spec will run on your computer, and asks twice:

```
$ factory approve DEMO-1
This spec runs these commands on your computer, now and during the build:
  slug-tests  python3 -m unittest tests.test_slugify
Run them now? [y/N] y
Running the checks:
  tests       ok, passes
  slug-tests  ok, fails until the build

DEMO-1 version 1: Add slugify
docs/specs/demo/demo-1-slugify.v1.md

Checks: all 2 as expected
  1 prove the new behaviour: they fail now and must pass after the build
  1 guard what exists: they pass now and must still pass

The build may change 2 files (create 1, change 1, delete 0), in 1 chunk:
  1. Add slugify
Protected files among them: none

Nothing for you to check after the build.

Approve this spec? Nothing can change it afterwards. [y/N, d for details, o to open it] y
Approved: docs/specs/demo/demo-1-slugify.v1.approval.json
Committed 2 files as 5b7e0c2d91 in /home/you/textkit
```

`tests` is your own check, which has to keep passing. `slug-tests` is the spec's, which has to fail now,
because `slugify` does not exist yet. `d` shows the details, and `o` opens the spec.

**3. Build.** This takes minutes and costs money. Until it ends, do not edit files or switch the branch:

```
$ factory build DEMO-1
Building DEMO-1 version 1: Add slugify
Until it ends, do not edit files in /home/you/textkit or switch its branch.
[1/4] Checking the starting point
        Checks: all 2 as expected
        ok, 6s
[2/4] Chunk 1 of 1: Add slugify
        writing the code, attempt 1 of 3
        ok, 95s, $0.31
        checking the change
        ok, 4s
        committing
        ok, 0s: 8e1f0a7c3d
[3/4] Checking the finished work
        ok, 3s
[4/4] Reviewing the changes
        ok, 30s, $0.25

Built: DEMO-1 version 1, $0.56
Build report: docs/builds/demo-1-v1-20261228T101500123456Z.md
Records: .factory/runs/DEMO-1/20261228T101500123456Z

Next: factory close DEMO-1
```

If a check fails, the chunk is tried again with the failure. If the build stops, `factory status DEMO-1`
says why and how to go on.

**4. Close.** Before the merge, a session goes through the review's findings and the manual criteria with
you, and writes the close record. Then the factory checks the record, commits it and prints the clean-up:

```
$ factory close DEMO-1
...
docs/specs/demo/demo-1-slugify.v1.close.md is complete
Committed 2 files as 9c4d1a0e3f

DEMO-1 version 1 is closed on demo-1, ready to merge. A commit made after this needs another
factory close DEMO-1 before the merge.

After the merge, in /home/you/textkit:
  git switch main
  git branch -d demo-1
```

**5. Merge** the branch as you always do, with a pull request or with `git merge demo-1`, but not with a
squash: the factory finds the build by its commits. Then run the clean-up that `factory close` printed.

## Add your own guardrail

A rule starts as words that an LLM follows, and can end as a check that software runs. This repo's rule
GIT-1 went that way.

### 1. Write the rule in prose

Put it in `AGENTS.md` (or `CLAUDE.md` where a folder has no `AGENTS.md`) or a file in `.claude/rules/`. The
builder follows it and the reviewer judges it: the LLM enforces it, so it may miss it.

```markdown
- Read a branch name from its full ref (`git symbolic-ref HEAD`, `%(refname:lstrip=2)`), never with
  `--short` or `%(refname:short)`, which print `heads/<name>` when a tag has the same name.
```

### 2. Give it an id

An id in brackets at the start makes it a rule that a check can name: the line now starts with
`- [GIT-1] Read a branch name from its full ref`. Nothing else changes yet.

### 3. Add a check that names it

A check in `.factory/guardrails.json` lists the id under `rules`. From now on the same code always gets the
same answer: software enforces it. This is `branch-names`, which fails when the code asks git for a short
branch name:

```json
{
  "version": 1,
  "checks": [
    {"id": "branch-names", "rules": ["GIT-1"], "timeoutSec": 60,
     "run": "git grep --untracked -nE '(refname|upstream|push|symref):short|symbolic-ref.*--short|--abbrev-ref' -- factory phiwer ':!*/tests/*'; [ $? -eq 1 ]"}
  ]
}
```

The reviewer still reads the rule, because a check usually covers only part of it. Where rules come from:
when a build taught you something, the close session proposes a prose rule from that lesson.

## More rules, step by step

### 1. Compile and lint

**Problem:** a build that does not compile, or breaks the style, is only noticed by the tests or the review.
Add the cheap checks first, because the first one that fails ends the run. Software enforces them.

```json
{"version": 1, "testPaths": ["tests/**"], "checks": [
  {"id": "lint", "run": "ruff check ."},
  {"id": "tests", "run": "python3 -m unittest discover -s tests", "timeoutSec": 900}]}
```

### 2. Protected and shrink-only files

**Problem:** a builder could change the rules or the tests that judge it. The rule files (`AGENTS.md`, `CLAUDE.md`)
and all under `.claude` folders (`**/.claude/**`) are always protected; `protectedPaths` adds files that no build may change unless the spec names
them, and you see that when you approve. `shrinkOnlyPaths` lists
files from which lines may be removed but none added, such as a list of known violations. Software enforces
both.

```json
{"version": 1, "checks": [], "protectedPaths": ["architecture-tests/**"],
 "shrinkOnlyPaths": ["architecture-tests/known-violations.txt"]}
```

### 3. ADRs as rules

**Problem:** your architecture decisions live in ADRs, which nobody checks. `ruleFiles` makes each matched
file a rule, and a check names one by its path. An ADR that a check names is enforced by software; any
other is still read and judged by the LLM.

```json
{"version": 1, "ruleFiles": ["docs/adr/*.md"], "checks": [
  {"id": "architecture", "run": "python3 -m unittest tests.test_architecture",
   "rules": ["docs/adr/0003-no-network-in-textkit.md"]}]}
```

### 4. Critic lenses of your own

**Problem:** your project has risks of its own that a generic design review misses. A critic lens is a
checklist for one kind of risk, which a critic, an LLM, applies to the design. Write a file with one
`## <name>` heading per lens, a "Use when:" line and a checklist, and name it in `lensFile` in
`.claude/workflow/project-config.json`. Git ignores that file; create it by hand or with `/phiwer:wf-init`.
The LLM enforces it.

```json
{"specDir": "docs/specs", "lensFile": ".claude/critic-lenses.md"}
```

## More

| Topic | Where |
|---|---|
| A stopped build | [factory/README.md](factory/README.md#after-a-stopped-build) |
| Worktrees | [factory/README.md](factory/README.md#where-a-ticket-is-worked-on) |
| Models and cost limits | [Workers](factory/README.md#3-workers) |
| The keys of `.factory/config.json` | [Config keys](factory/README.md#config-keys) |
| The spec format | [factory/spec-template.md](factory/spec-template.md) |
| The keys of `.factory/guardrails.json` | [phiwer/references/guardrails.md](phiwer/references/guardrails.md#config-factoryguardrailsjson) |
| The skills, and what surrounds them | [docs/reference.md](docs/reference.md): [tiers](docs/reference.md#tiers), [critic lenses](docs/reference.md#critic-lenses), [discovery](docs/reference.md#discovery), [Jira](docs/reference.md#jira), [`project-config.json`](docs/reference.md#project-config), [token usage](docs/reference.md#token-usage) |
| Upgrading | [docs/upgrading.md](docs/upgrading.md) |
