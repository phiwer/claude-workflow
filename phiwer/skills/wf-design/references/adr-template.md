# ADR template

For a decision that binds later tickets too: would someone on another ticket need to know it, or be wrong to
do the opposite? Otherwise the spec's Architecture decision is enough. If the project has a template of its
own, use that, and keep the Rule line.

An accepted ADR is not rewritten. A new decision gets a new ADR, and the old one only gets the status
`Superseded by ADR-<number>`. The title states the decision, since it is what a search finds.

```markdown
# ADR-<number>: <the decision, such as "Aggregates refer to each other by id only">

- **Status:** Proposed | Accepted | Rejected | Deprecated | Superseded by ADR-<number>
- **Date:** <YYYY-MM-DD>
- **Rule:** <what every later change must do or not do, in one sentence>
- **Enforced by:** <the ArchUnit test, lint rule or guardrail check, or "review">

## Context
<2 to 4 sentences: the problem or constraint that forced a decision.>

## Decision
<1 to 3 sentences.>

## Alternatives
- <option>: lost because <reason>

## Consequences
- <what becomes harder, or what we gave up>
```
