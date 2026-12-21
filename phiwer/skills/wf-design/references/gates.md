# Planning gates

Exit criteria, not steps. Work on them in any order; keep the checklist in the doc current.
Each gate has a pass test and the most common way it is faked.

## 1. Problem stated

**Pass:** the Problem section explains, in 3–5 plain sentences, what is wrong or missing and
for whom, and the user has agreed to that wording. A non-engineer could understand it.

**Faked when:** the problem statement is really a solution statement ("we need a cache").
Ask what goes wrong today without it.

## 2. Assumptions challenged

**Pass:** the doc lists the assumptions the design rests on (about load, users, data,
callers, ownership, existing behaviour). Each is written as `A<n> [verified: <source>]`, where
someone looked at the source, or as `A<n> [accepted]`, a risk that the user took, with what happens
if it is wrong (`If wrong: ...`). Any other assumption has been removed.

**Faked when:** assumptions are listed but none were checked. Anything about how the current
system behaves should be verified in code, not asserted.

## 3. First design proposed by Claude, argued to a choice

**Pass:** Claude proposed an initial design in prose before the user presented theirs; the
user and Claude argued it into the chosen approach; the Plan section describes it jargon-light
with a block diagram where that helps.

**Faked when:** the chosen design is the user's first idea with no real alternative
considered. If nothing was argued, ask what the design would look like if the main constraint
were different.

## 4. Alternatives recorded

**Pass:** every serious option considered and rejected is in Decisions, as
`D<n>: X over Y, because Z`, and in Alternatives with the argument, including ones the critic or
goldfish raised and the user rejected.

**Faked when:** the sections contain strawmen nobody seriously considered. They should hold the
options someone would plausibly propose again later.

## 5. File-level plan and acceptance criteria

**Pass:** `factory check <ID> --run-checks` exits 0. Run it again whenever the chunks, checks or
criteria change. What it cannot judge also holds:
- **Chunks:** each is one commit that passes every check on its own. Its file lines name every
  file it creates, changes or deletes, tests and docs included, with a concrete change. They are a
  permission: the builder can change nothing else. `covers:` names the chunk's criteria.
- **Checks:** the commands that prove the criteria, beyond those in `.factory/guardrails.json`.
- **Acceptance criteria:** one observable behaviour each, with concrete values, including what must
  not change. Each names a check or is `manual`. The check of a `new` one fails before the build,
  because the behaviour is missing.

**Faked when:** file lines like "update service layer as needed", a check that would pass without
the behaviour, or a `manual` criterion that a command could judge. A chunk that cannot be verified
without a later chunk is too small or cut in the wrong place.

## 6. Goldfish clean

**Pass:** a fresh goldfish, given only the doc path, explains the goal and the relevant parts
of the current system correctly, and its guess-list is empty or trivial. For large tier, the
critic also returns no blocker or major findings. If a round cap (see `tiers.md`) is hit
first, the gate passes only when the user explicitly accepts the residual items; record them in
the Decisions log, not under Open questions, since a spec with an open question cannot be approved.

**Faked when:** the Elephant added context to the goldfish's brief, or the same subagent was
reused after the doc changed. Always a new subagent, always only the doc path.
