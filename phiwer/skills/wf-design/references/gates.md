# Planning gates

Exit criteria, not steps. Work on them in any order, but settle gate 7 before gate 5; keep the checklist in the doc current. The approval removes it.
Each gate has a pass test and the most common way it is faked.

## 1. Problem stated

**Pass:** Intent explains, in 3–5 plain sentences, who needs what, what goes wrong today
and what outcome will show that it is solved, and the user has agreed to that wording. A non-engineer could understand it.

**Faked when:** the problem statement is really a solution statement ("we need a cache").
Ask what goes wrong today without it.

## 2. Assumptions challenged

**Pass:** you and the user went through the assumptions the design rests on (about load, users, data,
callers, ownership, existing behaviour). Each has been either verified (with a file reference
or a researcher finding), accepted by the user as a known risk, or removed. Only the accepted ones, which are not
proven, stand under `### Assumptions` in Decision, each with what happens if it is wrong.

**Faked when:** assumptions are listed but none were checked. Anything about how the current
system behaves should be verified in code, not asserted.

## 3. First design proposed by Claude, argued to a choice

**Pass:** Claude proposed an initial design in prose before the user presented theirs; the
user and Claude argued it into the chosen approach; Decision describes it jargon-light
with a block diagram where that helps.

**Faked when:** the chosen design is the user's first idea with no real alternative
considered. If nothing was argued, ask what the design would look like if the main constraint
were different.

## 4. Alternatives recorded

**Pass:** every serious option considered and rejected is under `### Alternatives` in Decision with the reason it
lost, the rejected placement first, including ones the critic or goldfish raised and the user rejected.

**Faked when:** it contains strawmen nobody seriously considered. It should hold the
options someone would plausibly propose again later.

## 5. File-level plan and acceptance criteria

**Pass:** the table in Chunks lists every file to create or change with what changes and why,
grouped into chunks that can each be implemented and verified on their own, with dependencies
between chunks stated. Each File cell holds the full repo-relative path of every file the chunk
creates, changes or deletes, each in backticks, test files included; no abbreviations such as
`.../x.md`. A row whose chunk must change or remove existing tests says `may change existing tests`
in its Change cell and why; new tests don't need it. Acceptance criteria state how we will know it works: one observable
behaviour each, edge cases and failures included, with concrete values and the test that shows it, what
happens by default, and what must not change. Each row names the criteria it serves. For large tier,
`### Rollout` in Interfaces and details says how it gets to production and back. `check-spec.py` finds no problems (`writing-a-spec.md`).

**Faked when:** entries like "update service layer as needed". Every entry should name a file
and a concrete change. A chunk that cannot be verified without a later chunk is too small or
cut in the wrong place.

## 6. Goldfish clean

**Pass:** no round and no last read is due (`/wf-design` Step 5), the goldfish explained the goal and the relevant
parts of the current system correctly, and each guess, contradiction, Blocker and Major is fixed or rejected with a
reason. The user can accept whatever is still open after the last round, a wrong explanation too; record
it as an accepted assumption.

**Faked when:** the Elephant added context to a brief, or the same subagent was reused after the doc
changed. Always new subagents, with nothing but the lines that Step 5 shows.

## 7. Architecture decision made by the user

**Pass:** the user chose where the new behaviour lives, from concrete options, before the file plan was
written (`architecture-decision.md`). The doc has the placement, the owner's responsibility in one
sentence, the downside, the option that lost, and the expected size of everything that can grow. If the project has
ADRs, the ones that bind are named with their rule, and the placement breaks none of them. The C1, C2 and C3
diagrams show that placement.

**Faked when:** Claude chose and the user only approved the whole doc, the responsibility needs an
"and" to hold two unrelated things, or a size is "small" without a number.
