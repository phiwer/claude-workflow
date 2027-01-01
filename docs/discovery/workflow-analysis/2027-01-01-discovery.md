---
title: How the workflow works in practice
slug: workflow-analysis
status: concluded
date: 2027-01-01
previous:
---

# How the workflow works in practice

A *ticket* is one change; those of this project are numbered CW-1, CW-2 and so on. A *spec* is the written plan of a
medium or large ticket. A ticket goes through *phases*: design, build and close. A *session* is one conversation with
Claude, and an *agent* is a fresh helper that a session starts for one job, such as reading a spec or building one step
(a *chunk*). The *ledger* is a file per ticket that records how many tokens each phase used. The *commit gate* refuses a
commit whose files have not passed the project's checks. The *plugin* is what users install: the prompts, agents and
scripts in `phiwer/`.

This snapshot is not a feature idea. It is an analysis of the plugin and of its own records, made on 2027-01-01 at the
maintainer's request, and kept here so that the tickets that came out of it can be traced. It keeps the sections of a
discovery so that the workflow's tools can read it. No diagrams were drawn: the evidence is in tables.

## 1. Summary
The way the workflow is built holds up: work can stop and go on at any point, each step of a build gets a fresh builder,
and the reviewers that run the code find real defects. Four things do not match what the documentation says. The records
that the roadmap argues from were made with an older copy of the plugin than the one in the repository, so eight finished
tickets had never been used in real work. About half of the money goes into the design phase, and very little into the
length of the prompts, which several open tickets try to reduce. The commit gate has holes, and this project does not use
it on itself. Half of all tickets take the short path for small changes, which is barely checked and leaves no record.
Sixteen tickets, CW-32 to CW-47, came out of it.

## 2. Problem and opportunity
- **Who:** the maintainer, who is also the main user, and wants this workflow to be the lean one: firm where a mistake is
  costly, and light everywhere else.
- **What goes wrong:** changes to the workflow are decided from its own records. Where those records are incomplete or
  come from an older version, the next change is aimed at the wrong thing. Twenty-one tickets were finished in two days,
  faster than any of them could be observed in use.
- **Why now:** five more tickets (CW-27 to CW-31) had just been added to the roadmap from the same records.
- **The question asked:** what works and should be protected, where practice differs from what the prompts and the guide
  say, where there is too much or too little process for the risk, and which bugs and hazards the scripts have.

## 3. Actors and systems
- **Developer:** describes the problem, decides, approves the spec, answers questions during a build.
- **Design session:** writes the spec with the developer. It is the expensive one: it runs on the strongest model and keeps
  the whole conversation.
- **Readers:** agents that read the spec before the approval. The *goldfish* says where it had to guess, the *critic* says
  what the design missed. A *Major* is a finding that the critic grades as a likely failure.
- **Build session and implementers:** the build session directs; one fresh implementer builds, checks and commits each
  chunk.
- **Code reviewer:** an agent that compares the result with the spec and the project's rules, and may run the tests.
- **Scripts:** say where a ticket stands, check a spec, run the checks, record the tokens, collect the facts of a close.
- **Commit gate:** a hook of Claude Code that starts a script before each git command.

## 4. Today and proposed

What the documentation says, and what the records show. File references are to the repository at commit `403e6f2`
(plugin 7.6.0). Line numbers have moved since: CW-23 (7.8.0) moved parts of the skills into references.

| The docs say | What the records show |
|---|---|
| A merged change is what users run (the marketplace follows `main`) | The installed plugin was 7.1.0. The sessions of CW-24 loaded their prompts from the copy of 7.0.2, those of CW-19 and CW-23 from 7.1.0, while `main` went from 7.2.0 to 7.6.0. So CW-15, CW-16, CW-17, CW-18, CW-19, CW-21, CW-22 and CW-24 had not run in any ticket. No close had used `close-check.py`. The cheap test runner of CW-17 never ran: CW-19 used Sonnet for it, CW-24 Opus. |
| "Broken code isn't committed" (`README.md:11`) | This repository has had no `.claude/guardrails.json` since 5.0.0 (`88ff5f6`). The gate and the check runner, 1,441 lines with 1,799 lines of tests, have never judged one of its own builds. |
| Researchers keep code out of the design session (`docs/guide/working-effectively.md:25`) | No researcher was started in any of the ten designs from CW-3 to CW-24. Eleven design sessions read about 2.7 MB of command output themselves. |
| A second review round runs only when the fixes change what gets built (`wf-design/SKILL.md:310-312`) | It ran in five of five designs since that rule. It found new Majors in three of them. |
| The readers have read what is approved | Every spec since the `unread:` key exists has it: CW-19, CW-23 and CW-24. CW-24, a large ticket, was approved with Decision and Scope unread. |
| A mistake found in the spec saves a rebuild (`working-effectively.md:29-30`) | The retrospectives of CW-3, CW-4, CW-5, CW-6, CW-7 and CW-24 say that the readers missed what the implementer or the code review found by running the code. Implementers noted 5, 9 and 8 gaps of the spec in CW-8, CW-9 and CW-13, and none stopped. |
| Build and close run on Sonnet (`docs/guide/phases.md:19-25`) | Nine of ten build sessions ran on Opus. CW-26 (7.7.0), merged during this analysis, now sets the model by phase. |
| After a long build, the close starts in a new session (CW-19) | All ten closes ran in the session of their build, as the versions they ran on said. The hand-off of CW-19 has not run yet. A close read 55 to 88 thousand tokens of context with each call, a build 24 to 36 thousand. |
| The developer decides the tier, the placement, the critic and the implementer | 149 of 156 answers were the first, recommended option. One ticket asks 13 to 20 questions. |
| The ledger holds the main session and every agent (`docs/guide/configuration.md:150-152`) | Each phase records before its last steps. About a quarter of the tokens of the recorded sessions came after the last record. The close row of CW-5 has 104,599 tokens, and 1.68 million follow it. |
| Small is for "a couple of files" (`wf-design/references/tiers.md:9-10`) | Eleven of 21 finished CW tickets were small. Seven changed four files or more, ten have no ledger, and CW-18 was ticked although one of the things it names was not built. |
| Manual criteria are checked later | CW-6 AC14 and AC15 ("before 6.0.0 is released"), CW-7 AC8 and CW-3 AC4 and AC5 are still open, and no list names them. CW-23 was then merged with its manual check (AC8) not run. |
| The tests guard the behaviour of the prompts | `test_plugin.py` checks with about 150 assertions that a prompt contains a sentence. The retrospectives of CW-6 and CW-7 say so themselves: it shows the wording, not that a session follows it. |

**Proposed.** Run on the current plugin and let the ledger say which version ran. Close the holes of the gate. Let the
ledger count a whole phase. Give small tickets a check against their own text. Let a design review end when it stops
finding things, and ask the developer fewer questions that only confirm. The tickets are in section 10.

## 5. Scope
**In scope**
- The plugin as it was on `main` at `403e6f2`: every skill, agent, reference, hook and script, the README, the roadmap, the
  guide, the experiment on the implementer's model, and `test_plugin.py`.
- The ledgers of CW-3 to CW-24, and the As-built, Accepted gaps and Retrospective of the ten archived CW specs.
- The local transcripts of the sessions that those ledgers name, for what the ledgers do not hold: questions asked,
  commands run, reports of the readers, and which copy of the plugin was loaded.
- The scripts, tried in scratch repositories.

**Out of scope**
- Other projects that use the plugin, apart from one count of gate refusals in section 7.
- The software factory, which has its own repository.
- Live runs of Claude Code to see which commands start the hook. That is the first step of CW-35.
- The ledgers of WF-1, WF-2 and WF-3: older versions of the script counted them 1.4 to 3 times too high.

## 6. How it works

### How the numbers were made
- **Cost.** Token counts of the ledger rows, times the prices that `docs/experiments/implementer-model.md:29-30` uses: 2
  and 10 dollars for a million input and output tokens on Sonnet, 4 and 20 on Opus, cache reads at a tenth of the input
  price and cache writes at 1.25 times. Haiku was taken as a third of Sonnet. These are estimates. Since the ledger
  misses what comes after each record, read them as proportions.
- **Sessions.** The files `token-session-*.json` in `.claude/workflow/` say which responses belong to which ticket and
  phase. The transcript of each session gave the calls to tools and agents.
- **Answers.** An answer counts as "first option" when the label of the first option of the question is in the recorded
  answer. A label that two options share could be counted wrongly; the labels seen were distinct.
- **Review rounds.** Taken from the reports that the readers handed back in the design transcripts: the goldfish's verdict
  and its numbered guesses, and the critic's last line with its counts.
- **Scripts.** The two worst holes of the gate and the verdict patterns of `run-agy.py` were reproduced by hand. Three
  agents tried the other scripts in scratch repositories and replayed real data; those results are marked "replay" in
  section 7 and were not all run a second time.

### Where the money goes
The ten medium and large tickets cost about 125 dollars as recorded.

| Ticket | Tier | Tokens (millions) | Design | Build | Close | Total ($) | Design share |
|---|---|---|---|---|---|---|---|
| CW-3 | medium | 5.3 | 2.48 | 2.20 | 0.49 | 5.17 | 48% |
| CW-4 | large | 11.6 | 6.50 | 5.29 | 0.41 | 12.18 | 53% |
| CW-5 | medium | 3.7 | 2.20 | 2.03 | 0.19 | 4.44 | 50% |
| CW-6 | large | 18.4 | 8.10 | 9.79 | 0.57 | 18.47 | 44% |
| CW-7 | medium | 7.1 | 4.14 | 1.55 | 1.07 | 6.75 | 61% |
| CW-8 | medium | 12.3 | 5.93 | 3.89 | 2.19 | 12.02 | 49% |
| CW-9 | medium | 18.8 | 10.58 | 6.10 | 2.31 | 18.98 | 56% |
| CW-13 | medium | 15.2 | 7.57 | 6.75 | 2.21 | 16.54 | 46% |
| CW-19 | medium | 14.7 | 6.74 | 3.49 | 1.59 | 11.81 | 57% |
| CW-24 | large | 18.1 | 9.56 | 6.84 | 2.15 | 18.55 | 52% |

CW-22, the one small ticket with a ledger, cost 1.94 dollars, with its review.

| Where | Share of the 125 dollars |
|---|---|
| Design, main session | 31% |
| Design, goldfish and critic | 16% |
| Design, diagrams | 1.6% |
| Design, other agents | 2.5% |
| Build, main session | 10% |
| Implementers, in build and close | 23% |
| Code reviewers, in build and close | 8% |
| Close, main session | 6.5%, too low: see the ledger findings |
| Other agents in build and close | 1.3% |

- **The design session is the largest single item.** It makes 23 to 86 calls, and reads 60 to 100 thousand tokens of
  context with each.
- **The length of the prompts is not.** The text of `/wf-design` and its references is about 12 thousand tokens. Cutting
  4 thousand saves about 0.3 million cache-read tokens in a design, or 12 cents of a ticket that costs 12 to 19 dollars.
  The approved spec of CW-23 says the same ("the token saving is small").
- **In raw tokens the picture is different.** 89% of all tokens are cache reads, which cost a tenth. The roadmap quotes raw
  tokens, which makes the main sessions look larger than they are in money.

### Where the attention goes
Answers to the questions that the sessions asked, in 22 sessions.

| Phase | Answers | First, recommended option |
|---|---|---|
| Design | 116 | 112 |
| Build and close | 40 | 37 |

| Question in a design | Asked | First option taken |
|---|---|---|
| Placement | 11 | 11 |
| Approval | 11 | 11 |
| Tier | 10 | 10 |
| Implementer | 9 | 9 |
| Problem | 6 | 6 |
| Findings | 6 | 6 |
| Branch | 5 | 5 |
| Critic | 5 | 5 |
| Pull request | 3 | 3 |

A design asked 6 to 14 questions and a build with its close up to 10. CW-24 asked 20 in all.

### What the design reviews found
The five designs since CW-7 made one round the rule. Counts are Blocker, Major and Minor of the critic; no critic
reported a Blocker.

| Ticket | Tier | Round 1: goldfish | Round 1: critic | Round 2: goldfish | Round 2: critic |
|---|---|---|---|---|---|
| CW-9 | medium | GAPS, 6 guesses | 1 Major, 6 Minor | READY | 0 Major, 3 Minor |
| CW-13 | medium | GAPS, 2 | 1 Major, 9 Minor | GAPS, 1 | 1 Major, 2 Minor |
| CW-19 | medium | GAPS, 4 | 2 Major, 5 Minor | GAPS, 5 | 2 Major, 4 Minor |
| CW-23 | medium | GAPS, 1 | 1 Major, 5 Minor | READY | 0 Major, 2 Minor |
| CW-24 | large, two critics | GAPS, 4 | 7 Major, 5 Minor | GAPS, 3 | 5 Major, 10 Minor |

- Every first round had at least one Major, so a rule "a second round when the first found a Major" always runs it.
- A fix brings new findings, as it does in code. Since there is no third round, what is fixed after the second is read by
  nobody, and becomes `unread:`.
- In a second round the critic is told to report only on what changed, and still reports 2 to 5 Minors.

### What ran
| Agent | Dispatches in ten tickets | Outcome in the ledger |
|---|---|---|
| Implementer | 34 | 33 `DONE`, none `STOPPED` or `BLOCKED`; one in CW-6 was stopped by the session |
| Code reviewer | 22 | 8 of 22 recorded. Today's script finds all 22 in the transcripts: 19 `CLEAN`, 3 `VIOLATIONS` (replay) |
| Goldfish | 20 | 2 of 20 recorded |
| Critic | 15 | none: it has no verdict word |
| Diagrammer | 17 | 3 of 17 recorded |
| Researcher | 0 | |

The outcomes are missing because the sessions ran old copies of the recording script, not because the agents gave none.

| Small ticket | Files changed, specs and roadmap not counted |
|---|---|
| CW-1 | 10 |
| CW-10 | 7 |
| CW-11 | 3 |
| CW-12 | 3 |
| CW-14 | 6 |
| CW-15 | 3 |
| CW-16 | 3 |
| CW-17 | 4 |
| CW-18 | 9 |
| CW-21 | 11 |
| CW-22 | 7 |

## 7. What changes in the system

### Strengths to protect
- **The state of a ticket is in its spec and its commits.** Every skill starts from `phiwer/scripts/ticket.py`. IDs that
  are the start of another (CW-1 and CW-13), upper and lower case, Windows line ends and a close that stopped after the
  archive all gave the right answer.
- **One fresh implementer for each chunk, with a brief of four lines** (`wf-build/SKILL.md:54-75`). What it decides alone
  comes back as `Gap:` and `Deviation:` lines in the commit message, which keeps the build session small.
- **Reviewers that run things.** The code review and the implementers found what the readers of the text did not.
- **"Seen once" before a rule** (`wf-close/SKILL.md:117-122`). After more than thirty tickets `AGENTS.md` has one rule, and
  a mistake that came back became a test (CW-11).
- **`Not seen failing:` lines.** A test that nobody saw fail is named in As-built.
- **The form that the gate accepts.** Of 12,500 random commands, 8,300 were let through, and none of them made a commit
  in bash or zsh (replay). Options such as `-a`, `--amend` and `--no-verify`, and path tricks, are refused.
- **The arithmetic of the ledger.** No response is counted twice across 375 transcripts, and 25 of 33 phase rows equal a
  recount exactly (replay).
- **The version check in CI.** No commit on `main` broke it.

### More process than the risk asks for
- **Shorter prompts for the sake of tokens.** See "Where the money goes".
- **Review rounds.** A sixth of the cost, a second round that does not settle, and many Minors to go through.
- **Questions that confirm.** 95% take the proposal.
- **Fixes of Minors at the close.** Six closes in a row, CW-7 to CW-24, started an implementer and a reviewer for them. In
  CW-4, CW-8 and CW-19 such a fix brought new findings. CW-28 covers it.
- **A version number in each spec.** 7.2.0, 7.4.0 and 7.5.0 were each taken by two tickets on one day, and CW-23 was
  designed as 7.6.0 and released as 7.8.0.
- **A limit in bytes as the only budget.** `/wf-build` was at 8,989 of 9,000 bytes, so each change had to reword
  something. `/wf-design`, without a limit, grew from 21,047 to 28,534 bytes in two days. CW-23 has since brought them to
  8,720 and 23,226 bytes, and gave `/wf-design` a limit too.

### Less guard than the risk asks for
- **Small tickets.** Nothing compares the result with the ticket's text, and afterwards `ticket.py` says `state: none`.
- **Large tickets.** Nothing limits what may be `unread:` at the approval.
- **What starts the gate.** The hook runs only for `"if": "Bash(git *)"` (`phiwer/hooks/hooks.json`). Claude Code's docs
  call that filter best-effort. The script refuses `/usr/bin/git commit`, `env git commit` and `command git commit` when
  it gets them, so the filter is what lets them through.
- **The version of Claude Code.** `onFailure` needs 2.1.295 or later by its docs, and no page of the guide names a lowest
  version.
- **Accepted gaps.** Each spec has them, and no list collects them.

### Bugs and hazards
"By hand" was reproduced in this analysis; "replay" by an agent in a scratch repository or on real data; "code" by
reading.

| # | Where | What happens | Checked |
|---|---|---|---|
| 1 | `run-guardrails.py` `free_paths()`, used by `judge()` in `commit_gate.py` | The paths that need no pass come from `.claude/workflow/project-config.json`, which git ignores. With `{"specDir":"src"}` written there, an unpassed change in `src/` is committed. | by hand |
| 2 | `commit_gate.py` `judge()` | A commit of only free paths may have a line `Workflow: <ID> chunk <n>`, and `ticket.py` then counts that chunk as done. | by hand |
| 3 | `run-guardrails.py` `DROPPED_PREFIXES` | A file under `.claude/workflow/` that a commit takes is never judged, when git does not ignore the folder. | replay |
| 4 | `close-check.py` `drift()` | A merge of `main` after the review counts as drift: 17 files for CW-24, none its own. | code, replay |
| 5 | `close-check.py` `changes()` | On the default branch the facts about the diff and the Chunks table are "not checked". | code, replay |
| 6 | `ticket.py` `docs_in()` | Only checked-out copies are read. An approved spec on a branch that is not checked out gives `state: none`, and a new design starts. | code, replay |
| 7 | `ticket.py` `newest()`; `close-check.py` `merged()`, `stale_worktrees()` | After a squash or rebase merge the state is `unclear`, and the worktree never counts as merged. | replay |
| 8 | `ticket.py` `judge()` | `closed` is reached at the first of the two commits of a close, so the rest cannot be resumed. | replay |
| 9 | `ticket.py` `progress_lines()`, `run-guardrails.py` `_table_rows()` | A `## Chunks` inside a code block is read as the real one and can make an unbuilt spec `built`. | replay |
| 10 | The record step of each skill | What a phase does after it records is in no row. | recount |
| 11 | `record-token-usage.py` `_record()` | The transcript is read four times while it is still written: 8 of 33 records are off by one response. | recount |
| 12 | `record-token-usage.py` `_total()` | The total comes from a side file by the name of the phase, not from the ledger. | replay |
| 13 | `phiwer/agents/critic.md`, `OUTCOME_RE` | The critic has no verdict word, so no outcome is recorded. | code |
| 14 | `run-agy.py` `VERDICTS`, `find_verdict()` | The critic's pattern wants lower case, so the reports that critics write count as none. A `VIOLATIONS` report followed by "not CLEAN until" is read as `CLEAN`. | by hand; 14 of 31 reports by replay |
| 15 | `run-agy.py` | It waits 30 s longer than `--timeout`, has no retry (CW-30), and gives a traceback for a `--doc` that does not exist. | replay |
| 16 | `run-guardrails.py` `write_report()` | A file name that is not UTF-8, or a file that cannot be read, gives a traceback and exit 1 where the contract says 2. | replay |
| 17 | `run-guardrails.py` `grow_only_failures()` | Lines added to a test file without a final newline count as a removed line. | replay |
| 18 | `run-guardrails.py` `--report` | A report path that git shows makes its own pass invalid. | replay |
| 19 | `.github/workflows/test.yml` | It runs on `push` only: two branches with the same new version both pass, and `main` fails after the second merge. | replay |
| 20 | `check-rule-citations.py` `TAG_PATTERN` | `(UTF-8)` and `(ISO-8601)` count as ticket tags that no spec cites. | replay |
| 21 | `check-rule-coverage.py` `adr_status()` | It reads fewer forms of a status than `list-adrs.py`, and lists a superseded ADR as active. | replay |
| 22 | `archive-spec.py` | Run from a subfolder, it archives into that subfolder. A spec outside the spec folder is moved into the archive. | replay |
| 23 | `check-spec.py`, `ticket.py`, `check-docs.py` | `<https://…>` counts as a placeholder. A quoted status is read by one script and refused by another. | replay |
| 24 | `close-check.py` `run()` | An unknown option is ignored: `--clean-up` prints the report. | code |
| 25 | `ticket.py` | One worktree with a broken `.git` link makes every ticket `unclear`. | replay |

**Hazards that are no bugs**
- **The test suite.** 392 tests took four to four and a half minutes in a row on a busy machine, `test_commit_gate.py`
  alone 88 to 146 seconds. Every review pass runs it.
- **Temp files that stay.** 26 `token-session-*.json`, five `*-pr.md` of small tickets and the context file of a discovery
  were in `.claude/workflow/`.
- **The gate's contract, written twice.** `phiwer/references/guardrails.md` and `docs/guide/guardrails-reference.md` are
  kept in step by hand. The review of CW-24 found a limit that was taken out of one although it still held.
- **Refusals about form.** In the transcripts of another project, with the gate before CW-24, about 16 of 19 refusals were
  about how the command was written and 3 about a missing pass. The count is rough.

### Drift
- `/wf-build` Step 2 names `.claude/agents/compliance-reviewer.md`, and `code-reviewer.md` "Constitution Alignment"
  sections. Both are from the agents that `/wf-init` wrote until CW-8.
- The roadmap's entry of CW-23 still named 12 KB and 10 KB as targets, after its spec had settled on 24.5 KB and 17 KB.
  The close of CW-23 has corrected the entry.
- In `docs/guide/upgrading.md`, a link called "Config" leads to the sections of a spec.
- CW-18 is ticked; its retry in `run-agy.py` was not built, and its ADR status was aligned only in part (number 21).

## 8. Decisions and alternatives
- **Tickets.** On 2027-01-01 the maintainer asked for tickets from this analysis. CW-32 to CW-47 are in `ROADMAP.md`, with
  the order to build them.
- **A command that starts each phase in a new session:** not proposed any more. While this analysis ran, CW-26 was built
  as a part of the plugin that sets the model by phase, because the maintainer starts phases with `/clear` in one
  session. That settles the builds on Opus.
- **Updating the installed plugin:** a step to do first, not a ticket. CW-32 makes a stale copy visible.
- **Skipping the second review round for medium tickets (CW-31):** not supported as a rule by tier. It found Majors in two
  of four medium designs. CW-43 proposes to end the review when it stops finding things, and to try CW-31 on every second
  ticket.
- **Shorter prompts to save tokens:** lost in the design of CW-23 already, and the numbers here agree. Shorter prompts may
  still be followed better; nothing measured that.
- **Fewer C4 diagrams:** stays dropped (CW-20). Diagrams are 1.6% of the cost.
- **One session that builds every chunk:** not proposed. The maintainer measured it, and it was worse and cost more.

## 9. Open questions
- Which wrapped commands start the hook: `env git`, `command git`, `(git …)`, `time`, `nohup`, `exec`, `xargs`? Claude
  Code's docs do not say. CW-35 tries it first.
- Does a Claude Code older than 2.1.295 let a command go on when the hook fails? Taken from its docs, not tried.
- Are the critic's Majors real? Every first round had one, and no critic reported a Blocker. Nothing here judges them.
- Does the close in a fresh session (CW-19) cost less, and does the test runner on Haiku (CW-17) run? Neither has been
  used in a ticket yet.
- Is `agy` kept? CW-45 starts with that decision.
- Is "95% take the proposal" special to a developer who wrote the workflow? All answers are from one person.
- The counts marked "replay" come from scripts in a temporary folder, which were not all run twice.
- All ten tickets were built on two days, in one repository, mostly on prompts and scripts. Harder code may look different.

## 10. Proposed tasks
The full text of each ticket is its entry in `ROADMAP.md`; it is not repeated here. The last column names the rows of the
table of bugs, or the part of this page, that the ticket answers.

| ID | Title | Description | Depends on | Suggested tier | Answers |
|----|-------|-------------|------------|----------------|---------|
| CW-32 | The ledger says which plugin ran | A version column in the ledger, a fixed last line for the critic that is recorded as its outcome, and the model of the phase in a phase row. | none | small | 13, "What ran" |
| CW-33 | The gate takes its free paths from a commit | The paths that need no pass are read from a commit, a `Workflow:` line needs its pass also on free paths, and a taken file under `.claude/workflow/` is refused. | none | medium | 1, 2, 3 |
| CW-34 | The check runner gives a verdict where it crashes | Exit 2 in place of a traceback, no false failure for lines added without a final newline, and no report path that git shows. | CW-33 | small | 16, 17, 18 |
| CW-35 | Start the gate for every command that can commit | Try which commands start the hook, then widen or drop the filter, and name the lowest version of Claude Code. | CW-33 | medium | "What starts the gate" |
| CW-36 | The close report shows the ticket's own drift | Drift without merges of `main`, the facts also on the default branch, and unknown options refused. | CW-30 | small | 4, 5, 24 |
| CW-37 | Find a ticket that is not checked out | Look at branches too, cope with a squash merge, let a close resume after its first commit, ignore `## Chunks` in a code block, and show the commits of a ticket without a spec. | CW-34, CW-36 | medium | 6, 7, 8, 9, 25 |
| CW-38 | The ledger counts the whole phase | Count what comes after the record, read the transcript once, take the total from the ledger, and drop the side files. | CW-32 | medium | 10, 11, 12 |
| CW-39 | A report of what ran | From the ledger alone: version, models, dispatches and outcomes, with a line for each fact that differs from what the plugin says. | CW-38 | small | section 4 |
| CW-40 | No two tickets take the same version | No version in a spec, or a version set after each merge; CI that sees a clash before the merge. | none | small | 19 |
| CW-41 | A small ticket is checked against its text | List what the ticket asks for as done or left out, record its tokens by default, and propose medium for a ticket with many parts. | none | small | "Small tickets" |
| CW-42 | This repository builds with its own guardrails | A config with the docs check and the tests, and test files that run side by side. | CW-33, CW-34, CW-40 | small | section 4, "The test suite" |
| CW-43 | A design review that ends when it stops finding things | Blocker and Major only in a second round, a stop when the counts do not fall, and no Decision, Scope or criteria unread in a large ticket. | CW-31, CW-32 | medium | "What the design reviews found" |
| CW-44 | One question for the plan of a design | Tier, branch and readers in one question with the proposal first; the implementer named in the approval. | CW-43 | small | "Where the attention goes" |
| CW-45 | The second model reads verdicts as written, or goes | Decide whether `agy` stays; if so, read the verdict from its own line. | CW-30, CW-32 | small | 14, 15 |
| CW-46 | Four fixes in the check scripts | Tags that are no tickets, one reader for the status of an ADR, archiving from the root only, one reading of the frontmatter. | CW-30 | small | 20, 21, 22, 23 |
| CW-47 | Leftovers, and one wording of the gate's limits | Remove two names from old agents, correct a link, and tie the two lists of limits together. | CW-28, CW-35 | small | "Drift", "The gate's contract" |

CW-27 and CW-31, which were open before, each got one dated sentence in the roadmap with what this analysis adds to them.

## 11. Revision log
- 2027-01-01: first snapshot. The plugin was read at `403e6f2` (7.6.0). CW-29 (7.6.1) and CW-26 (7.7.0) were merged while
  the analysis ran, and CW-23 (7.8.0) before it was written down; what they change is noted where it matters. CW-32 to
  CW-47 were added to the roadmap.
