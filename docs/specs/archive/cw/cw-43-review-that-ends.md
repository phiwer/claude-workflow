---
title: A design review that ends
ticket: CW-43
status: built
superseded-by:
tier: medium
implementer: sonnet
implementer_effort: medium
unread: AC3, AC4, Interfaces; Decision, AC2, AC5, AC6, chunk 2 (goldfish only)
---

# A design review that ends

## Intent
- **Who and what:** A developer pays for review rounds that keep finding new things. Nobody reads the fixes of the second round, so specs are approved with parts that only their writer has read: in CW-24, a large ticket, the decision and the scope.
- **Why now:** The second round of the first five designs since CW-7 found new Majors in three.
- **Outcome:** The developer is told when a spec is not getting better, and chooses what to do. In a large ticket, a fresh reader sees the decision, scope and criteria after the second round changed them.

## Decision
The session compares what the two rounds counted, and says when the second is no better. In those five designs, by today's rules: CW-19.

After the second round there can be one **last read**: one new goldfish, on the unread parts only. It checks that they are clear, not right, so the user is still told that no critic saw them. This loosens the limit of CW-7. Nobody reads the fixes after it, so the review still ends.

The approval commit keeps the counts, since the approval deletes the line of gate 6.

- **Placement:** extend Step 5 of `phiwer/skills/wf-design/SKILL.md`, with one rule in `phiwer/agents/critic.md`
- **Responsibility:** Step 5 decides who reads a design, how often, and when that ends.
- **Because:** all rules about rounds stay together.
- **Downside:** a reopened design gets no Minors in its first round either, since its brief has a `Changed:` line too.
- **Public interfaces:** the line of gate 6; the message of the approval commit
- **Expected sizes:** at most three goldfish and two rounds of critics for one approval
- **Decided by:** Philip Werner, 2027-01-02

### Alternatives
- A reference file: lost because the rules would stand in two places.
- A script that compares the counts: lost because it is much code for two numbers.
- No extra reader: lost because the user reads for intent, not for what no longer fits.
- A critic for the last read, or a full third round: lost because it costs more and can bring new Majors at the last moment.
- The trial of CW-31 from the roadmap: lost because its rule is now in use.

### C1 System context
No change at this level.

```mermaid
---
title: "C1 System context: a design review that ends"
config:
  flowchart:
    wrappingWidth: 320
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
The prompts of a skill and an agent change; no script does.

```mermaid
---
title: "C2 Containers: a design review that ends"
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
    Hk["<b>Hooks</b><br/>[Container: hooks.json]<br/>Run before git commands"]:::unchanged
  end

  CC -->|"loads"| Sk
  Sk -->|"dispatches"| Ag
  Sk -->|"runs"| Sc
  Sk -->|"commits the spec, with the counts per round"| Git
  Sc -->|"reads"| Git
  CC -->|"before a git command"| Hk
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
Step 5 of `wf-design` gets the comparison and the last read; the critic leaves out Minors in a second round.

```mermaid
---
title: "C3 Components: the end of a design review"
config:
  flowchart:
    wrappingWidth: 320
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Dev(["<b>Developer</b><br/>[Person]<br/>Decides on the findings"]):::unchanged
  Spec["<b>Spec</b><br/>[Document in the git repository]<br/>The draft design with the gate 6 line"]:::unchanged
  subgraph Sys["claude-workflow [Containers: skills, agents]"]
    D["<b>wf-design</b><br/>[Component: skill]<br/>Step 5 owns the rounds, the comparison<br/>of their counts, and the last read"]:::changed
    Go["<b>goldfish</b><br/>[Component: agent]<br/>Is the spec clear enough to build?"]:::unchanged
    C["<b>critic</b><br/>[Component: agent]<br/>Is the design right? In a second round<br/>only Blocker and Major"]:::changed
    Ga["<b>gates.md</b><br/>[Component: reference]<br/>When gate 6 passes"]:::changed
    T["<b>tiers.md</b><br/>[Component: reference]<br/>Who reads, per tier"]:::unchanged
  end

  D -->|"doc path, what changed;<br/>once more for the last read"| Go
  D -->|"doc path, what changed"| C
  D -->|"reads"| Ga
  D -->|"reads"| T
  Go -->|"reads"| Spec
  C -->|"reads"| Spec
  D -->|"writes counts and<br/>unread parts"| Spec
  D -->|"says when the doc is<br/>not getting better"| Dev

  subgraph Legend
    direction LR
    L0[Changed]:::changed
    L1[Unchanged]:::unchanged
    L0 ~~~ L1
  end
  Legend ~~~ Sys
```

## Acceptance criteria
- AC1: When its brief has a `Changed:` line, the critic shall report only Blockers and Majors, and end with `0 Minor, 0 Nit`. Test: `phiwer/scripts/tests/test_plugin.py`
- AC2: When the critics that read in both rounds have at least one Blocker or Major in the second, and together no fewer than in the first (2 then 2), the session shall say with the findings that the doc is not getting better, name both counts, and recommend a split. Test: `phiwer/scripts/tests/test_plugin.py`
- AC3: When the goldfish lists at least one guess in the second round, and no fewer than in the first (1 then 4), the session shall say so too, but recommend only a last read. Test: `phiwer/scripts/tests/test_plugin.py`
- AC4: Each comparison stands on its own; when both apply, the split is recommended. Nothing is said for one that fell (7 then 5), ended at 0, or lacks a count, as after `UNCLEAR`. Test: `phiwer/scripts/tests/test_plugin.py`
- AC5: The last read reads all that is `unread:`, after the fixes. The session offers it when AC2 or AC3 applied and something is `unread:`. A large ticket with Decision, Scope or a criterion in there gets it without a question. Only a fix that would need a second round makes a part `unread:`. Test: `phiwer/scripts/tests/test_plugin.py`
- AC6: There is one last read at most, until a design is reopened. What it read stays in `unread:`, marked `(goldfish only)`; what is fixed after it is unmarked. An `UNCLEAR` goes to the user as an open point. Reopening drops the mark. Test: `phiwer/scripts/tests/test_plugin.py`
- AC7: The line of gate 6 shall hold the count of each reader in each round, and a last read that is due. Test: `phiwer/scripts/tests/test_plugin.py`
- AC8: The approval commit shall have one `Review:` line with the rounds and counts. Test: `phiwer/scripts/tests/test_plugin.py`
- AC9: (manual) The next second round has no Minor, unless it follows `UNCLEAR` and reads the whole doc; the approval commit has the counts.
- Default: a case that Step 5 does not cover goes to the user.
- Unchanged: when the second round runs and who reads in it; what the ledger records.

## Scope
- **Out of scope:** the questions of a design (CW-44), reviews of a build, the goldfish's report, any script.
- **Stop if:** the text does not fit in 24,500 bytes without dropping a rule.

## Interfaces and details
Discovery: `docs/discovery/workflow-analysis/2027-01-01-discovery.md`. Earlier specs: CW-7 (`docs/specs/archive/cw/cw-7-one-review-round.md`): changed, one last read by a goldfish after the second round, and no Minors in it; CW-23 (`docs/specs/archive/cw/cw-23-slim-skills.md`): still holds, with its limit for the size of `SKILL.md`.

Step 5 has bold paragraphs, which `ReviewRoundTest.paragraph()` finds by name. The last read becomes a new one, **Last read.**, between "After the second round." and "Later changes.". "There is no third round" stays. The brief of the last read is the one of a second round, with a `Changed:` line that names what is `unread:`. `SKILL.md` has 24,009 bytes today, and the new text adds some 800 to 1,000, so some 300 to 500 bytes of Step 5 have to go by tighter wording.

A later change that comes when the second round is used up is `unread:`, so the last read covers it, if AC5 asks for one and it was not used yet.

### Interfaces
The line of gate 6. The number is the listed guesses of a goldfish, or the Blockers and Majors of a critic. A goldfish that answered `UNCLEAR` has that word in place of its number, such as `round 1 (goldfish UNCLEAR, critic 2)`:

```
- [ ] 6. Goldfish clean (large: critic clean too): round 1 (goldfish 4, critic 2, security 1); next: goldfish, critic on Interfaces and details, AC4
- [ ] 6. Goldfish clean (large: critic clean too): round 1 (goldfish 4, critic 2); round 2 (goldfish 1, critic 1); next: last read, goldfish on Decision, AC4; unread: Decision, AC4
- [x] 6. Goldfish clean (large: critic clean too): round 1 (goldfish 4, critic 2); round 2 (goldfish 1, critic 1); last read (goldfish 1); unread: Decision (goldfish only), AC4
```

The message of the approval commit (Step 7 notes the counts before it removes Gates):

```
CW-43 Approve design

Review: round 1 (goldfish 4, critic 2); round 2 (goldfish 1, critic 1); last read (goldfish 1)
```

## Chunks
- **Impact:** the line of gate 6: the templates and `phiwer/scripts/tests/fixtures/spec.md` hold it without rounds and stay. No script reads it or `unread:`. `phiwer/scripts/record-token-usage.py` reads the `Findings:` line, whose form stays. "No third" in `docs/guide/phases.md` and the limit in `docs/guide/working-effectively.md`: chunk 2. `tiers.md` and `critic-lenses.md` in `phiwer/skills/wf-design/references/` still hold and stay. The meaning of `unread:`, "parts that no reviewer read", stands in `phiwer/skills/wf-design/references/writing-a-spec.md` and `docs/guide/specs.md`: chunk 2.

| Chunk | File | Change | For |
|-------|------|--------|-----|
| 1 | `phiwer/agents/critic.md`, `phiwer/scripts/tests/test_plugin.py` | Under `Changed:` in The brief: with this line, report only Blockers and Majors. A test for it | AC1, AC9 |
| 2 | `phiwer/skills/wf-design/SKILL.md` | Step 5: the two comparisons in "After the second round.", the new "Last read.", the exception in "Later changes.", and in "The line of gate 6" the counts, `next:` for a last read, and what `unread:` holds. Step 7: the `Review:` line. Tighter wording to stay under the limit | AC2, AC3, AC4, AC5, AC6, AC7, AC8 |
| 2 | `phiwer/skills/wf-design/references/gates.md` | Gate 6 passes when no round and no last read is due | AC5 |
| 2 | `phiwer/skills/wf-design/references/reopen.md` | Move the parts of `unread:` to `next:` without `(goldfish only)` | AC6 |
| 2 | `phiwer/skills/wf-design/references/writing-a-spec.md`, `docs/guide/specs.md` | `unread:` also holds parts that only the goldfish of the last read has seen | AC6 |
| 2 | `docs/guide/phases.md`, `docs/guide/working-effectively.md` | The last read, and what the user is told when a spec is not getting better | AC2, AC3, AC5 |
| 2 | `phiwer/scripts/tests/test_plugin.py` | Tests for the new rules in `ReviewRoundTest`; may change existing tests: `test_gate_6_holds_what_a_fresh_session_needs` expects the examples without counts | AC2, AC3, AC4, AC5, AC6, AC7, AC8 |
| 2 | `phiwer/.claude-plugin/plugin.json` | The version one step above `main`, set at the close | CI (`.github/check-version.py`) |

Chunk notes: the chunks do not need each other.

### Chunk progress
- [x] Chunk 1: Blocker and Major only in a second round
- [x] Chunk 2: Compare the rounds, and one last read
- Build review: CLEAN after 1 pass(es) on 130df32..b3a6fb4; python3 phiwer/scripts/check-docs.py, python3 .github/run-tests.py green; main: merged 130df32; guardrails: PASS
- Build review: CLEAN after 1 pass(es) on 5e7040f..761513f; python3 .github/run-tests.py, python3 phiwer/scripts/check-docs.py green; main: up to date

## As-built

- Deviation: the Chunks row for `phiwer/.claude-plugin/plugin.json` was added at the close, on the user's yes: the design had no version bump, and CI needs one.
- Deviation: to stay under 24500 bytes, explanatory sentences were also cut or shortened outside Step 5 (intro, Input, Steps 0, 2, 2b, 3, 4, 6, 7), not only in Step 5; no rule was dropped.
- Deviation: in "After the second round." the comparison of the counts stands before the sentence on open points, and "Nobody reads the fixes made here" is gone since the last read may read them.

### Accepted gaps
- AC9 (manual) is not checked. The user accepted on 2027-01-02 to close without it: it shows only in a later design that runs with the new rules.

### Retrospective
- **Gaps:** the design had no version bump, which CI needs; found at the close, not by a reader or the reviewer of pass 1. It did not say where in Step 7 the counts are noted (the implementer of chunk 2 reported it).
- **Went well:** each chunk and the build review passed the first time.
- **To change:** the tests only show that the prompts say the right thing; AC9 shows whether a session follows them. The size limit of `SKILL.md` forced cuts outside Step 5, and few bytes are left.
- Seen once: a design that changes the plugin without a row for its version.
- Seen once: a Chunks row that named the version, which `check-version.py` refuses in an open spec.
