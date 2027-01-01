---
title: Reduce Jira to status changes and one closing comment
ticket: CW-3
status: built
superseded-by:
structure: legacy
tier: medium
implementer: opus
implementer_effort: medium
updated: 2026-12-31
---

# Reduce Jira to status changes and one closing comment

## Problem
- **Who and what:** Someone who follows a ticket in Jira gets up to a dozen comments from the workflow, most of which say
  nothing they need. The skills carry a Jira branch in nearly every step, and a list of what was posted already.
- **Why now:** That list is one of the two reasons for the context file, which CW-6 wants to reduce.
- **Outcome:** A ticket moves to In Progress, later to In Review, and has one comment that says what was delivered.

## Context
`phiwer/references/jira.md` has seven operations, ten milestone keys and a state per ticket in the context file. `/wf-design`,
`/wf-build` and `/wf-close` post comments. That state is the `jira` object in the ticket's context file: `commented`, `skipped`,
`disabled`, `noIssue`, and `statuses` for a status name that the user picked. When `/wf-build` goes on into `/wf-close` in the same
session, `/wf-close` skips its Step 0 and relies on the Jira state that the build has read.

Discovery: none. Earlier specs: `WF-1` (`docs/specs/archive/wf/wf-1-jira-integration.md`): changed: one comment per ticket, and no Jira
state per ticket. Setup, tool mapping and finding a status by its name still hold.

### Assumptions
- A1: A transition to the status that the issue has already is skipped, so it needs no memory. Verified in
  `phiwer/references/jira.md`; it needs the present status, so `/wf-close` must load `getIssue`, which it does not do today, and read the
  ticket again just before the move.
- A2: An interruption of `/wf-close` between its commit and its Jira step is rare. Accepted; if wrong: the comment and the move to
  In Review are missing, and the user makes them by hand; a rerun after the comment posts it twice. Verified in `phiwer/skills/wf-close/SKILL.md`, Step 7: the commit comes first.
- A3: A build that waits for the user is no longer visible in Jira. Accepted by the user, 2026-12-31.

## Architecture decision
- **Placement:** extend `phiwer/references/jira.md`; the calls stay in `/wf-design` and `/wf-close` and leave `/wf-build`
- **Responsibility:** `jira.md` says how a skill reads, moves and comments a Jira ticket.
- **Because:** the skills that start and finish a ticket know when its status changes; the build does not.
- **Rejected placement:** the rules inside `/wf-design` and `/wf-close`, without `jira.md`: they would stand twice, and load without Jira too.
- **Expected sizes:** comments per ticket: 1. Nothing grows.
- **Decided by:** Philip Werner, 2026-12-31

## C4 diagrams

### C1 System context
Fewer calls to Jira.

```mermaid
---
title: "C1 System context: Jira"
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Dev(["<b>Developer</b><br/>[Person]<br/>Decides and approves"]):::unchanged
  WF["<b>claude-workflow</b><br/>[System: Claude Code plugin]<br/>Designs, builds and closes tickets"]:::changed
  CC["<b>Claude Code</b><br/>[External system]<br/>Runs skills, subagents and hooks"]:::unchanged
  Git["<b>Git repository</b><br/>[External system]<br/>Code, specs and rules"]:::unchanged
  Jira["<b>Jira</b><br/>[External system]<br/>Ticket and its status"]:::unchanged

  Dev -->|"starts skills, answers questions"| WF
  WF -->|"prompts, scripts"| CC
  WF -->|"reads, commits"| Git
  WF -->|"status, one comment"| Jira

  subgraph Legend
    direction LR
    L0[Changed]:::changed
    L1[Unchanged]:::unchanged
    L0 ~~~ L1
  end
  Legend ~~~ Dev
```

### C2 Containers
The skills change; no script does.

```mermaid
---
title: "C2 Containers: Jira"
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  CC["<b>Claude Code</b><br/>[External system]"]:::unchanged
  Git["<b>Git repository</b><br/>[External system]<br/>Code, specs and rules"]:::unchanged
  Jira["<b>Jira</b><br/>[External system]"]:::unchanged
  subgraph Sys["claude-workflow [System]"]
    Sk["<b>Skills</b><br/>[Container: Markdown prompts]<br/>One per phase"]:::changed
    Ag["<b>Agents</b><br/>[Container: Markdown prompts]<br/>Fresh-context roles"]:::unchanged
    Sc["<b>Scripts</b><br/>[Container: Python]<br/>Deterministic steps"]:::unchanged
  end

  CC -->|"loads"| Sk
  Sk -->|"dispatches"| Ag
  Sk -->|"runs"| Sc
  Sc -->|"reads"| Git
  Sk -->|"status, one comment"| Jira

  subgraph Legend
    direction LR
    L0[Changed]:::changed
    L1[Unchanged]:::unchanged
    L0 ~~~ L1
  end
  Legend ~~~ CC
```

### C3 Components
The build loses its Jira part.

```mermaid
---
title: "C3 Components: skills"
config:
  flowchart:
    wrappingWidth: 360
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  J["<b>Jira</b><br/>[External system]"]:::unchanged
  subgraph Sys["Skills [Container]"]
    D["<b>wf-design</b><br/>[Component: skill]<br/>Starts the ticket, makes the offers"]:::changed
    B["<b>wf-build</b><br/>[Component: skill]<br/>No Jira any more"]:::changed
    C["<b>wf-close</b><br/>[Component: skill]<br/>Comments and moves to In Review"]:::changed
    I["<b>wf-init</b><br/>[Component: skill]<br/>Maps five tools, two more on request"]:::changed
    R["<b>jira.md</b><br/>[Component: reference]<br/>Operations, offers, closing comment"]:::changed
  end

  D -->|"follows"| R
  C -->|"follows"| R
  I -->|"follows"| R
  D -->|"In Progress, offers"| J
  C -->|"comment, In Review"| J
  B -->|"goes on in, when clean"| C

  subgraph Legend
    direction LR
    L0[Changed]:::changed
    L1[Unchanged]:::unchanged
  end
  Legend ~~~ D
```

## Plan
| When | What | Where |
|---|---|---|
| A design starts without a ticket | optional: offer to create one | `/wf-design` |
| A design starts | read the ticket, move it to In Progress | `/wf-design` |
| The user approves the design | optional: offer a better title or description, if the ticket needs it | `/wf-design` |
| The ticket is done | one comment, then In Review | `/wf-close`; for a small ticket `/wf-design` |

The two offers exist when their tools are in the config; `/wf-init` asks once whether to map them. Nothing is created or
changed without a yes. The rule of 5.6.0 stays: a ticket whose pull request the user put off gets its comment but keeps its status.

**Is there a Jira ticket?** Each session finds out for itself, in place of `noIssue`: `jira.enabled` is true, the ID has the shape of a
Jira key, and `getIssue` finds it. Otherwise it says so in one line and goes on without Jira. `/wf-design` shows the title of the
ticket it found, so that the user notices a wrong ID. `/wf-close` does this check also when `/wf-build` started it. A resumed
`/wf-design` does it before the offer at the approval, and does not move the ticket; one that reopens an approved or built design
does it at once and moves the ticket to In Progress. The `jira` block is read from
`{GIT_MAIN_ROOT}/.claude/workflow/project-config.json`, because a worktree may not contain that file.

**Without an ID**, `/wf-design` makes the offer to create a ticket after the tier is confirmed, as today. If the user declines,
`createIssue` is not mapped, or the call fails and the user goes on without it, it asks for an ID. That ID goes through the same
check, so an existing Jira ticket is still used.

**A status name that does not match:** the user picks one, and the choice goes into `jira.statuses` of that same file. Where
that write is refused (inside a worktree), the session uses the choice and shows the line to change.

### Alternatives
- A smaller Jira state per ticket: lost because the calls that are left need none.
- A setting for each offer: lost because leaving out the tool is a switch already.
- A script that calls Jira: lost because the tools are MCP tools, which only the session can call.
- A comment when a build stops: lost because it keeps a Jira branch in `/wf-build` for a reader who can ask.
- An offer to improve the text at the start too: lost because the scope is known only at the approval.

## Interfaces
- `jira.md` keeps Config schema, Operations, Tool loading, Failure policy and Transition by name. It gets Is there a ticket,
  Closing comment and Offers, and loses Ticket state, Comments, Milestone keys and Refreshing an existing ticket. In the
  Operations table `createIssue` and `updateIssue` are marked `(optional)`, and a
  `getIssue` that finds nothing no longer asks the user (AC7).
- The context file has no `jira` object any more.
- Failure policy: show the error and ask: retry, or go on without this update. The session's last message names each update left out.
  If it is the check's `getIssue` that failed, the rest of the session goes on without Jira;
  a failed `getIssue` or `listTransitions` during a move leaves out the move.
- Closing comment, at most 60 words: what was delivered, whether every criterion holds, one notable deviation if any, the pull
  request's link. For a small ticket the result of its checks takes the place of the criteria. Written for someone who watches the
  ticket: no phase label, file lists, commit ids, counts, spec text or secrets.
- Improving a ticket: present and proposed text side by side. Every requirement of the author stays, or the offer says which
  one goes and why. The order of the description and the rule for changing the title stay as they are in `jira.md` today. No
  comment about it. A small ticket gets no such offer.

## Acceptance criteria
- AC1: `phiwer/skills/wf-build/SKILL.md` and `phiwer/references/guardrails-build.md` shall not contain "jira" in any case. Test: `phiwer/scripts/tests/test_plugin.py`
- AC2: The Operations table shall list seven operations, with exactly `createIssue` and `updateIssue` marked optional. Test: `phiwer/scripts/tests/test_plugin.py`
- AC3: `commented`, `noIssue`, `jira.skipped`, `jira.disabled`, `design-chosen` and `description-updated` shall appear in no `.md` file under `phiwer/`. Test: `phiwer/scripts/tests/test_plugin.py`
- AC4 (manual): take a test ticket through design, build and close. It ends in In Review with exactly one comment.
- AC5 (manual): start a design without an ID, accept the offer of a ticket, refuse the better text. The ticket keeps its first text.
- AC6: A failed call: the reference shall say to show the error and ask: retry, or go on without this update, which the last message then names. Test: `phiwer/scripts/tests/test_plugin.py`
- AC7: The ID is no Jira key, or the ticket is not found: the reference shall say to go on without Jira after one line. Test: `phiwer/scripts/tests/test_plugin.py`
- AC8: `/wf-close` shall name `getIssue` among the tools it loads, and its paragraph "Started by `/wf-build`" shall say that the Jira check is not skipped. Test: `phiwer/scripts/tests/test_plugin.py`
- AC9: `jira.md`, Transition by name, shall name `project-config.json` and not the context file as the place of the user's choice. Test: `phiwer/scripts/tests/test_plugin.py`
- Default: without `jira.enabled`, no skill mentions or calls Jira.
- Unchanged: how a status is found by its name.

## Boundaries
- **Impact:** the `jira` object of the context file, the milestone keys and the section names that go: every mention is in the files
  of chunk 1, except in `docs/specs/archive/wf/wf-1-jira-integration.md`, which stays as history.
- **Out of scope:** other issue trackers; how `/wf-init` finds the server.
- **Stop if:** `/wf-build` turns out to need to know whether Jira is on.

## Implementation

| Chunk | File | Change | For |
|-------|------|--------|-----|
| 1 | `phiwer/references/jira.md` | As under Interfaces | AC2, AC3, AC6, AC7, AC9 |
| 1 | `phiwer/skills/wf-design/SKILL.md` | Input and Steps 0, 1, 2, 2b and 7: the check, In Progress, the two offers, one comment at the end of a small ticket and none before. Steps 2 and 8: updates left out. Remove the `jira` object in Step 3 and the comments in Steps 4 and 5 | AC3, AC4, AC5 |
| 1 | `phiwer/skills/wf-build/SKILL.md` | Remove Step 0 item 6, the comments in Step 1 and Step 2 item 8; renumber, and correct references to the numbers. `ToolSearch` stays in `allowed-tools`: `/wf-close` runs in the same session | AC1, AC3 |
| 1 | `phiwer/skills/wf-close/SKILL.md` | Step 0: own Jira check, also after `/wf-build`. Step 7: one comment and In Review. Step 8: updates left out | AC3, AC4, AC8 |
| 1 | `phiwer/skills/wf-init/SKILL.md` | Five operations are required; one question about the two optional ones, answered yes beforehand when they are mapped already. A yes without a fitting tool: say which is missing, and enable Jira without it. A no removes both from the config. "Use Jira?" no longer promises progress comments | AC5 |
| 1 | `phiwer/scripts/tests/test_plugin.py` | New class `JiraTest` | AC1, AC2, AC3, AC6, AC7, AC8, AC9 |
| 1 | `README.md`, `phiwer/.claude-plugin/plugin.json` | The Jira section; version 5.8.0 | AC4 |

Chunk notes: one chunk.

### Chunk progress
- [x] Chunk 1: Status changes, one comment, optional offers
- Build review: CLEAN after 1 pass(es) on 56f3708..57d3f39; python3 -m unittest discover -s phiwer/scripts/tests (109 tests) green; main: up to date

## Gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria, spec check passes
- [x] 6. Goldfish clean (large: critic clean too)
- [x] 7. Architecture decision made by the user

## As-built
- Chunk 1: when neither optional operation is mapped yet, the question of `/wf-init` marks no answer as recommended.
- not seen failing: `test_the_build_does_not_know_jira` for `guardrails-build.md`, which never mentioned Jira.
- Not exercised: AC4 and AC5 against a real Jira project. The user accepted this at the close (2026-12-31) and will report a bug if
  one shows up.
- Changed by CW-8 (docs/specs/archive/cw/cw-8-lean-init.md): the Jira setup moved from `/wf-init` to `phiwer/references/jira-setup.md`.

### Accepted gaps
- AC4 and AC5 are unchecked, see As-built.
- Transition by name saves the name of the transition that the user picked, and compares it with the ticket's status. When the two
  names differ, a ticket that is there already is not recognised. Found by the build review, not fixed.
- `/wf-design` shows the ticket's title and moves the ticket without a pause, so a wrong ID can move someone else's ticket. Asking
  when the key's prefix is not `jira.projectKey` would prevent it. Found by the build review, not fixed.

## Retrospective
- **Gaps:** the implementer found three small ones (an ID given after a declined offer, a failed `getIssue` during a move, no
  recommended answer in `/wf-init`). The build review found the two under Accepted gaps; the goldfish rounds had not.
- **Went well:** one chunk, one review pass, no stop. The old prompts were kept to see the later test assertions fail too.
- **To change:** WF-1 was also closed without a run against a real Jira, so the integration rests on reading alone.
- Seen once: a design that shows a value "so that the user notices" an error, and acts on it without a pause.

## Token Usage (all phases)

| phase | subagents | output (non-cached) | total tokens |
|-------|----------:|--------------------:|-------------:|
| wf-design | 3 | 33,366 | 2,948,367 |
| wf-build | 2 | 28,100 | 1,717,966 |
| wf-close | 0 | 3,687 | 670,332 |
| **grand total** |  | **65,153** | **5,336,665** |

_"output (non-cached)" is generated tokens, which are never served from cache; the remainder of each phase's total is input, the bulk of it cache reads._
