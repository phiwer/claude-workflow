# Guardrails

A guardrail is a command with a pass or fail result, such as the compiler, a linter or your tests, that each chunk has to pass
**before it is committed**. This page says what guardrails do for you, how to choose them, and how to start small. The exact format and
rules are in the [reference](guardrails-reference.md).

## Why have them

You can write "never call the database from a controller" in `CLAUDE.md`. An agent will mostly follow it, and a reviewing agent
will mostly notice when it didn't. An architecture test notices every time, and gives the same answer for the same code.

Guardrails use that difference in three ways:

- **The agent repairs its own mistakes.** It gets the output of the failed check while it still works on the chunk, instead of a review
  comment later.
- **It can't pass by moving the goalposts.** Tests, build files and rules are protected from the agent that has to satisfy them.
- **You review less.** Nobody has to look for what a check has already ruled out, so you can look at the design and the odd parts.

## Three layers

| Layer | Judged by | Good for |
|---|---|---|
| **Rules** in `AGENTS.md`, `CLAUDE.md` and `.claude/rules/` | Each agent, as it reads them | What can't be checked by a tool: intent, naming, trade-offs |
| **Guardrails** in `.claude/guardrails.json` | A script, before each commit | All that a command can decide |
| **Review** at the end of the build | A fresh agent with the spec and the rules | Whether the code does what the spec says |

Prefer the middle layer. When a mistake comes back, first ask whether a check can catch it, and write a rule only when none can.
`/wf-close` asks the same about the lessons of each ticket.

Your **CI** stays the authority for what gets merged. Guardrails bring its answer forward, to before the commit. They don't replace it.

## What happens to a chunk

```mermaid
flowchart LR
  A[Implementer writes<br/>code and tests] --> B{Only allowed<br/>files changed?}
  B -->|yes| C{Checks pass?}
  B -->|no| R
  C -->|yes| D[Commit gate:<br/>same files as checked?]
  C -->|no| R{Runs left?}
  R -->|yes| A
  R -->|no| U[Stops and asks you]
  D -->|yes| E[One commit]
  D -->|no| X[Commit refused]
```

An implementer has three runs by default (`maxAttempts`). After the last one it commits nothing and asks you, so a build doesn't
go round in circles on your account.

At the end of the build, the checks run once more over the whole result. A small ticket has no chunks, but its change goes
through the same checks.

## What the agent may not touch

Besides the checks, there are limits on which files may change:

| Limit | Meaning | Typical files |
|---|---|---|
| Scope, always on | Only files that the spec lists for the chunk | |
| `protectedPaths` | Not at all | Rules, ADRs, build files, architecture tests |
| `growOnlyPaths` | Add lines, but don't change or remove any | Tests |
| `shrinkOnlyPaths` | Remove lines, but don't add any | Lists of violations that you tolerate for now |

`growOnlyPaths` is the one to have from the first day. The easiest way to get a failing test to pass is to change the test, and this
closes it.

These limits are not absolute, they make it **your** decision. If a chunk really has to change a build file or an existing test, the
spec names the file, you see it when you approve and when the build starts, and you are asked once more at the commit.

## The commit gate

A hook looks at each `git commit` that Claude makes in a repo with guardrails. It refuses one whose files are not exactly those that
passed the last run. The agent can't forget the checks, or change "one small thing" after them.

A commit also holds **everything** that passed. The checks ran on all changes together, so they say nothing about a part of them. If
you have a stray file in the folder that doesn't belong in the commit, Claude asks you what to do with it.

The gate reads a commit in one simple form, and refuses what it doesn't understand:

```
git add -- <paths> && git commit -F <file>
```

Claude sometimes writes it another way, such as `git commit -am` or with `&& git log` behind it. It then gets a refusal that shows the
form, and tries again. You don't have to do anything. All variants are in the
[reference](guardrails-reference.md#the-commit-gate).

- Your own commits, outside Claude, are not affected.
- Files under `freePaths` need no pass. By default that is only `docs/specs/**`; `/wf-init` writes your spec folder and roadmap there.
- A commit that says it is a chunk always needs the pass of that chunk, also when it holds only a spec or the roadmap.
- Files under `.claude/workflow/` and `.claude/worktrees/` are never checked, so Claude can't commit them.
- You commit changes to `.claude/guardrails.json` yourself, outside Claude.

It guards against carelessness, not against an attack: commits that a script or `git merge` makes are not seen. See the
[limits](../../phiwer/references/guardrails.md#limits).

## Start small

Two or three checks that you trust are better than ten that you argue with. Run `/phiwer:wf-init` and take its proposal, or write
`.claude/guardrails.json` yourself.

**A TypeScript project:**

```json
{
  "version": 1,
  "checks": [
    {"id": "types", "run": "npx tsc --noEmit", "timeoutSec": 120},
    {"id": "lint", "run": "npm run lint", "timeoutSec": 120},
    {"id": "tests", "run": "npm test", "timeoutSec": 600}
  ],
  "protectedPaths": ["CLAUDE.md", "AGENTS.md", ".claude/rules/**", "package.json", "tsconfig*.json"],
  "growOnlyPaths": ["**/*.test.ts"]
}
```

**A Python project:**

```json
{
  "version": 1,
  "checks": [
    {"id": "lint", "run": "ruff check .", "timeoutSec": 60},
    {"id": "tests", "run": "python -m pytest -q", "timeoutSec": 600}
  ],
  "protectedPaths": ["CLAUDE.md", "AGENTS.md", ".claude/rules/**", "pyproject.toml"],
  "growOnlyPaths": ["tests/**"]
}
```

A Gradle example with architecture tests is in the [reference](guardrails-reference.md#the-config-file). Change the commands and paths to
yours, run each command once by hand, and commit the file. From then on it is active.

### What makes a good check

- **It passes today.** Otherwise every chunk fails for something it did not do.
- **It is steady.** A flaky test stops builds for no reason. Repair it or leave it out.
- **It is fast, and the cheapest is first.** The first failure ends the run, and each chunk runs the list at least once. Leave the
  slow end-to-end suite to CI.
- **It leaves no files behind.** A check that changes a tracked file, or makes one that git doesn't ignore, gives an error.
- **Its output says what is wrong.** The agent repairs what it can read.

### Then let it grow

1. **First week:** compile or type check, and tests. Protect your rules and build files; make tests grow-only.
2. **When a mistake comes back:** turn it into a lint rule or an architecture test, instead of another line in `CLAUDE.md`.
3. **For a rule that old code breaks:** freeze today's violations in a baseline, such as ArchUnit's freeze store, and put it in
   `shrinkOnlyPaths`. New code has to follow the rule, and the old list can only get shorter.
4. **When you have many rules:** give them ids, name them in `rules`, and see which ones no check covers. See
   [rule coverage](guardrails-reference.md#rule-coverage).
5. **In a team:** run the same commands in CI and protect the same paths there, for example with CODEOWNERS.

## Questions

**Do I need them?** No. Without `.claude/guardrails.json`, the implementer runs the tests that your `CLAUDE.md` names, also with three
runs, and nothing enforces it. Guardrails are worth it as soon as you don't want to read each diff yourself.

**A check fails and it isn't the agent's fault.** The implementer should stop and say so. Repair the check or the flaky test, then run
`/phiwer:wf-build <ticket>` again.

**Can I switch them off for one commit?** Make that commit yourself, outside Claude.

**Do they cost tokens?** A passing check costs next to nothing: a script runs it, and the agent sees a summary of at most 30 lines.
A failed one costs the repair, which is cheaper now than after a review.
