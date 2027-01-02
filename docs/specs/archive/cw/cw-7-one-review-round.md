---
title: Review a design in one round
ticket: CW-7
status: built
superseded-by:
structure: legacy
tier: medium
implementer: opus
implementer_effort: medium
updated: 2026-12-31
---

# Review a design in one round

## Problem
- **Who and what:** A developer who designs a ticket waits for up to three goldfish and then two critic rounds, one after the other. Each is paid again in the
  main session, which used 6.8 of the 8.8 million tokens of CW-6's design. Still, nobody reads the last fixes: in CW-4, CW-5 and CW-6 the user had to accept that.
- **Why now:** Design was the most expensive phase of each ticket from CW-3 to CW-6.
- **Outcome:** One review round, and at most a second one over what the first one changed. No reader is dispatched more than twice for one design.

## Context
Step 5 of `phiwer/skills/wf-design/SKILL.md` runs the goldfish until its list of guesses is trivial, and only then the critic. The limits are in
`references/tiers.md` next to it: 2 goldfish rounds for medium; 3 goldfish and 2 critic rounds for large. `references/gates.md` says when gate 6 passes. The agents
`phiwer/agents/goldfish.md` and `phiwer/agents/critic.md` get only the path of the doc, a lens critic also its lens (`references/critic-lenses.md`).
`phiwer/scripts/run-agy.py` can run a role on a second model (`phiwer/references/agy.md`).

Discovery: none. Earlier specs: `CW-6` (`docs/specs/archive/cw/cw-6-implementers-commit.md`): still holds.

### Assumptions
- A1: `run-agy.py` adds the text of `--brief` to the brief of a goldfish or critic, after the `Doc:` line. Verified in `phiwer/scripts/run-agy.py` (`run`).
- A2: No script reads the text of gate 6 or a number of rounds. Verified by a search of `phiwer/scripts/`.
- A3: A critic loses little by reading a draft that no goldfish has cleared. Accepted; if wrong: its findings overlap with the guesses.
- A4: 6.0.0 is not released, so this change belongs to it and needs no new version, like CW-10. Verified in `ROADMAP.md` (CW-6) and `plugin.json`.

## Architecture decision
- **Placement:** extend Step 5 of `/wf-design`
- **Responsibility:** Step 5 says how a design is reviewed: who reads when, what they are given, and when it ends. `tiers.md` says only who reads for each
  tier, and `gates.md` only when gate 6 passes.
- **Because:** the procedure then has one home, and no design loads another file.
- **Rejected placement:** a new `references/review-round.md`: it shortens the skill, but every medium and large design would load it as well.
- **Expected sizes:** readers per round: 1 to 4 (goldfish, critic, two lenses), plus those on `agy`. Rounds: 1 or 2.
- **Decided by:** the user, 2026-12-31

## C4 diagrams

### C1 System context
No change at this level.

```mermaid
---
title: "C1 System context: one review round"
---
flowchart TB
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Dev(["<b>Developer</b><br/>[Person]<br/>Decides and approves"]):::unchanged
  WF["<b>claude-workflow</b><br/>[System: Claude Code plugin]<br/>Designs, builds and closes tickets"]:::unchanged
  CC["<b>Claude Code</b><br/>[External system]<br/>Runs skills, subagents and hooks"]:::unchanged
  Git["<b>Git repository</b><br/>[External system]<br/>Code, specs and rules"]:::unchanged

  Dev -->|"starts skills, answers questions"| WF
  WF -->|"prompts, scripts"| CC
  WF -->|"reads, commits"| Git

  subgraph Legend
    direction LR
    L0[Unchanged]:::unchanged
  end
  Legend ~~~ Dev
```

### C2 Containers
The prompts of a skill and two agents change; no script does.

```mermaid
---
title: "C2 Containers: one review round"
config:
  flowchart:
    wrappingWidth: 320
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  CC["<b>Claude Code</b><br/>[External system]"]:::unchanged
  Git["<b>Git repository</b><br/>[External system]<br/>Code, specs and rules"]:::unchanged
  subgraph Sys["claude-workflow [System]"]
    Sk["<b>Skills</b><br/>[Container: Markdown prompts]<br/>One per phase"]:::changed
    Ag["<b>Agents</b><br/>[Container: Markdown prompts]<br/>Fresh-context roles"]:::changed
    Sc["<b>Scripts</b><br/>[Container: Python]<br/>Deterministic steps"]:::unchanged
    Hk["<b>Hooks</b><br/>[Container: hooks.json]<br/>Run on every Bash call"]:::unchanged
  end

  CC -->|"loads"| Sk
  Sk -->|"dispatches"| Ag
  Sk -->|"runs"| Sc
  Sc -->|"reads"| Git
  CC -->|"before a command"| Hk
  Hk -->|"runs"| Sc

  subgraph Legend
    direction LR
    L0[Changed]:::changed
    L1[Unchanged]:::unchanged
    L0 ~~~ L1
  end
  Legend ~~~ CC
```

### C3 Components
Step 5 of `wf-design` owns the rounds; the two readers learn what changed.

```mermaid
---
title: "C3 Components: the review of a design"
config:
  flowchart:
    wrappingWidth: 320
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Dev(["<b>Developer</b><br/>[Person]<br/>Decides on the findings"]):::unchanged
  Spec["<b>Spec</b><br/>[Document in the git repository]<br/>The draft design"]:::unchanged
  subgraph Sys["claude-workflow [Containers: skills, agents]"]
    D["<b>wf-design</b><br/>[Component: skill]<br/>Step 5 owns the review rounds"]:::changed
    T["<b>tiers.md</b><br/>[Component: reference]<br/>Who reads, per tier"]:::changed
    Ga["<b>gates.md</b><br/>[Component: reference]<br/>When gate 6 passes"]:::changed
    Go["<b>goldfish</b><br/>[Component: agent]<br/>Is the spec clear enough to build?"]:::changed
    C["<b>critic</b><br/>[Component: agent]<br/>Is the design right? General, or one lens"]:::changed
  end

  D -->|"doc path; in round 2<br/>also what changed"| Go
  D -->|"doc path; in round 2<br/>also what changed"| C
  D -->|"reads"| T
  D -->|"reads"| Ga
  Go -->|"reads"| Spec
  C -->|"reads"| Spec
  D -->|"fixes once per round"| Spec
  D -->|"findings, what is still open"| Dev

  subgraph Legend
    direction LR
    L0[Changed]:::changed
    L1[Unchanged]:::unchanged
    L0 ~~~ L1
  end
  Legend ~~~ Sys
```

## Plan
**First round.** The goldfish and the critic read the same draft at the same time. For large the critic is required, and up to two lenses can join. For medium the session recommends a critic or not, with the risk that is its reason, and the user decides before the round. It recommends one when the design has a risk that a fresh reader of the text would miss. Nobody edits the doc until
all reports are in, since the others are still reading it. Then the session merges them. It answers a guess itself when the
code or an earlier decision settles it, and asks the user otherwise; the user sees these answers together with the critic's findings and decides. The doc is fixed once.

**Second round.** It runs only when the fixes added or changed something that decides what gets built: a behaviour, an interface, an acceptance criterion,
a chunk, an assumption or the architecture decision. A clearer wording of what the doc or the code already said does not count. New agents in the same roles as in the first round
read the doc; a lens comes back only if one of its own findings led to a change. Their brief says where to look, not what changed or why. They read the whole doc, but
report only on the changed parts and what those break elsewhere. When the goldfish answered `UNCLEAR`, or explained the goal or the
system wrongly, there is always a second round: every reader of the first round comes back, lenses included, and all get and report on the whole doc, as in a first one.

**After the second round** there is no third. For each point that is still open the session proposes a fix or a reason to leave it, and the user
decides: accept it, change the spec, or split the ticket. Nobody reads fixes made here; the user accepts that with the approval.

**Later changes.** A change that the user or a comment on the pull request brings before the approval counts like a fix: if it decides what gets built, it gets the second
round, or is read by nobody when that is used up. A reopened design starts again: gate 6 is unticked and its note removed, the readers are chosen anew, and the first round
already has a `Changed:` line, with what is new since the approval and what the old note calls unread.

**The goldfish** lists a guess only if two sensible readings of the doc lead to a different behaviour, interface or structure, and names both. Smaller ones are only counted.

### Alternatives
- Goldfish first, then the critic, as today: lost because waiting costs more than some overlap in the findings.
- A second round over the whole doc: lost because a full second reading mostly finds new small guesses (WF-45: 25 in the first round, 21 in the second).
- Only the readers whose findings led to a change come back: lost because a fix for the critic can be unclear, and one for the goldfish technically wrong.
- No goldfish, only the implementer as a fresh reader: lost because a gap found there interrupts the build.
- Shorten `/wf-design` to 9,000 bytes too: lost because it risks losing rules, for an estimated 5 % of the main session's tokens.
- Replace `phiwer:researcher` with Claude Code's Explore agent: lost because it costs nothing while unused, and Explore is specific to Claude Code.

## Interfaces
**Brief of the second round**, for the goldfish and the critic. A lens critic gets its `Lens:` and `Checklist:` after it:
```
Doc: docs/specs/tra/tra-1544-refund.md
Changed: Interfaces, AC4, AC7, chunk 2
```
- `Changed:` names what changed since the last round: headings of the doc, and ids where there are some (`AC4`, `A1`, `chunk 2`). For something removed it names the heading that it stood under.
- With `agy`, the line goes into `--brief "Changed: …"`.
- **Report elsewhere:** outside the changed parts, the goldfish reports only a contradiction with them, the critic also a Blocker.

**Guesses** in the goldfish's report:
```
**Guesses:**
1. Refund of a cancelled order (AC3). Either it is refused, or it is accepted and does nothing. I took: refused. Belongs in: AC3.
Small ones, not listed: 4
```

**The line of gate 6** holds what a fresh session needs to go on:
```
- [ ] 6. Goldfish clean (large: critic clean too): round 1 (goldfish, critic, security); next: goldfish, critic on Interfaces, AC4
- [x] 6. Goldfish clean (large: critic clean too): round 1 (goldfish, critic, security); round 2 (goldfish, critic); unread: AC4
```
- `next:` names the readers of the second round and what they look at, or `the whole doc`. It goes when that round is done.
- The box is ticked when no round is due and no point is open, and unticked when a later change needs the second round. Points that wait for the user are under Open questions.
- `unread:` names what was fixed after the last round. At the approval `, accepted by the user on <date>` follows.

## Acceptance criteria
- AC1: Step 5 of `/wf-design` shall say that the goldfish and the critic read the same draft in parallel, and that nobody edits it until all reports are in. Test: `phiwer/scripts/tests/test_plugin.py`
- AC2: Step 5 shall name what leads to a second round (behaviour, interface, criterion, chunk, assumption, architecture decision) and that there is no third, and show the `Changed:` line. Test: `phiwer/scripts/tests/test_plugin.py`
- AC3: `goldfish.md` and `critic.md` shall both describe the `Changed:` line, and neither shall say that it gets only the path or that the critic comes after the goldfish. Test: `phiwer/scripts/tests/test_plugin.py`
- AC4: `goldfish.md` shall ask for both readings of each guess and for the number of small ones. Test: `phiwer/scripts/tests/test_plugin.py`
- AC5: `tiers.md` shall hold no number of rounds, and say for medium that the critic is decided before the first round. Test: `phiwer/scripts/tests/test_plugin.py`
- AC6: Neither `README.md` nor a Markdown file of `phiwer/skills/wf-design/` shall say `3 rounds`, `goldfish loop`, `critic loop` or `round cap`. Test: `phiwer/scripts/tests/test_plugin.py`
- AC7: `run-agy.py --role goldfish --doc doc.md --brief "Changed: AC4"` shall give a brief with the lines `Doc: doc.md` and `Changed: AC4`. Test: `phiwer/scripts/tests/test_run_agy.py`
- AC8 (manual): design the next medium or large ticket with it. Its gate 6 line has at most two rounds, the ledger at most two goldfish, and each guess names two readings.
- AC9: Step 5 shall say that after `UNCLEAR` or a wrong explanation the second round always runs, for all readers without the `Changed:` line. Test: `phiwer/scripts/tests/test_plugin.py`
- AC10: Step 5 shall say what a reopened design and a change after a round get, as under Later changes. Test: `phiwer/scripts/tests/test_plugin.py`
- AC11: Step 5 shall show the line of gate 6 with its readers, `next:` and `unread:`. Test: `phiwer/scripts/tests/test_plugin.py`
- Default: a case that Step 5 does not cover goes to the user.
- Unchanged: the critic's severities, the lenses, the researcher, small tickets, `/wf-discover` and its outsider rounds, the review in `/wf-build`.

## Boundaries
- **Impact:** `round cap` and the numbers of rounds: `tiers.md`, `gates.md`, Step 5 and `README.md`, all in chunk 1. "Only the doc path": the two agents, `critic-lenses.md`, `gates.md` and `agy.md`, chunk 1.
  The text of gate 6 in the templates stays. So do `docs/discovery/` and archived specs: they are history.
- **Out of scope:** a script or workflow that starts the readers.
- **Stop if:** a script turns out to depend on the rounds or on the goldfish's list of guesses.

## Implementation
| Chunk | File | Change | For |
|-------|------|--------|-----|
| 1 | `phiwer/skills/wf-design/SKILL.md` | Step 5: the review as under Plan and Interfaces, in place of the loop. Step 6: also the guesses. Step 1 (Reopen) and Step 7 (comments on the pull request) point to it | AC1, AC2, AC6, AC8, AC9, AC10, AC11 |
| 1 | `phiwer/skills/wf-design/references/tiers.md` | Who reads, per tier; "Round caps" goes, its advice to split moves to Step 5 | AC5, AC6 |
| 1 | `phiwer/skills/wf-design/references/gates.md` | Gate 6: passes when no round is due, the goldfish explained the goal and the system correctly, and each guess, contradiction, Blocker and Major is fixed or rejected with a reason. The user can accept whatever is still open after the last round, a wrong explanation too; it is recorded as an accepted assumption, as today | AC6 |
| 1 | `phiwer/skills/wf-design/references/critic-lenses.md` | The `Changed:` line, whenever Step 5 gives one (a second round, or the first one of a reopened design) | AC2 |
| 1 | `phiwer/agents/goldfish.md`, `phiwer/agents/critic.md` | The `Changed:` line, the goldfish's list of guesses, the descriptions | AC3, AC4 |
| 1 | `phiwer/references/agy.md` | `--brief` for the `Changed:` line, whenever Step 5 gives one | AC7 |
| 1 | `phiwer/scripts/tests/test_plugin.py`, `phiwer/scripts/tests/test_run_agy.py` | `ReviewRoundTest`; the brief of a second round | AC1, AC2, AC3, AC4, AC5, AC6, AC7, AC9, AC10, AC11 |
| 1 | `README.md` | The row of `/wf-design`, the tiers table and the sentence on caps below it | AC6 |

### Chunk progress
- [x] Chunk 1: Review a design in one round
- Build review: CLEAN after 1 pass(es) on 3d27578..5c4ce18; `python3 -m unittest discover -s phiwer/scripts/tests` green (218 tests); main: up to date
- Build review: CLEAN after 1 pass(es) on 3a9634d..9721e8a (the fix of one Minor and two Nits); `python3 -m unittest discover -s phiwer/scripts/tests` green (218 tests)

## Gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria, spec check passes
- [x] 6. Goldfish clean (large: critic clean too): two goldfish rounds and one critic; the user accepted on 2026-12-31 that nobody read the last fixes
- [x] 7. Architecture decision made by the user

## As-built
- Deviation (chunk 1): Step 7 also names what gate 6 has under `unread:` in the summary before the approval, because the user accepts it with that approval.
- Not seen failing (chunk 1): `RunAgyTests.test_the_brief_of_a_second_round`: `run-agy.py` already adds `--brief` after the `Doc:` line (A1), so the test only pins it.
- Deviation (review fix): `critic-lenses.md` no longer repeats when a lens comes back but points to Step 5, because the old rule was wrong after `UNCLEAR`.
- Changed by CW-13 (`docs/specs/archive/cw/cw-13-four-sections-to-approve.md`): the parts that no reviewer read move from the line of gate 6 to `unread:` in the
  frontmatter at the approval.
- Changed by CW-43 (`docs/specs/archive/cw/cw-43-review-that-ends.md`): after the second round there can be one last read by a new goldfish, and a critic reports no Minors or Nits on changes.

### Accepted gaps
- AC8 is not done. The user accepted on 2026-12-31 to close the ticket without it and to check it during the next medium or large design.

## Retrospective
- **Gaps:** two, both found in the build and not by the readers of the design. The doc did not say when a critic is recommended for medium (the implementer reported it). It named the
  `Changed:` line for "a second round" in the Implementation table, although Later changes also gives it to the first round of a reopened design (the review, after chunk 1).
- **Went well:** one chunk, no stop, first attempt, and both reviews CLEAN. Each criterion except AC8 has a test.
- **To change:** the tests only show that the prompts say the right thing. Whether a session follows them, and whether design gets cheaper, is seen first in AC8.
- Seen once: a short form in the file plan ("in a second round") that was narrower than the behaviour described under Plan. The implementer followed the file plan.

## Token Usage (all phases)

| phase | subagents | output (non-cached) | total tokens |
|-------|----------:|--------------------:|-------------:|
| wf-design | 6 | 59,525 | 4,660,887 |
| wf-build | 2 | 19,415 | 1,150,792 |
| wf-close | 2 | 10,621 | 1,242,984 |
| **grand total** |  | **89,561** | **7,054,663** |

_"output (non-cached)" is generated tokens, which are never served from cache; the remainder of each phase's total is input, the bulk of it cache reads._
