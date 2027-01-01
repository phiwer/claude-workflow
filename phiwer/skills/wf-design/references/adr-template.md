# ADR template

For a decision that binds later tickets too: would someone on another ticket need to know it, or be wrong to
do the opposite? Otherwise the spec's Architecture decision is enough. If the project has a template of its
own, use that. It needs the same frontmatter, the Rule line and the same four sections in this order, because
`check-docs.py` checks them; other content goes under a `###` heading in one of them.

An accepted ADR is not rewritten. A new decision gets a new ADR, and in the old one only the frontmatter changes:
`status: superseded`, `superseded-by: ADR-<number>` and `updated`. The title states the decision, such as
"Aggregates refer to each other by id only", since it is what a search finds.

- `status` is `proposed`, `accepted`, `rejected`, `deprecated` or `superseded`, written exactly so. Put no comment
  after it: the list of ADRs would show it.
- Quote a `title` in the frontmatter that contains a colon: `title: "Money: always in cents"`.
- All four sections are filled in when the status is no longer `proposed`.
- An ADR from before this structure can stay as it is with `status` and `structure: legacy` in its frontmatter.
  Never use that in a new one.

```markdown
---
title: <the decision>
status: proposed
superseded-by:
updated: <YYYY-MM-DD>
---

# ADR-<number>: <the decision>

## Context
<2 to 4 sentences: the problem or constraint that forced a decision.>

## Decision
<1 to 3 sentences.>

- **Rule:** <what every later change must do or not do, in one sentence>
- **Enforced by:** <the ArchUnit test, lint rule or guardrail check, or "review">

## Alternatives
- <option>: lost because <reason>

## Consequences
- <what becomes harder, or what we gave up>
```
