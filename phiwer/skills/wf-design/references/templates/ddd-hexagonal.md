# Design doc template: DDD / hexagonal backend

**Only for backends built with Domain-Driven Design and ports and adapters**: aggregates with
invariants, application services that reach the outside only through ports, and a domain free of
infrastructure. For anything else use `default`: these sections would invite the implementer to invent
structure that the codebase does not have. Selected with `"designTemplate": "ddd-hexagonal"`.

It adds one optional heading in Interfaces and details: Domain model.

Copy the block below into `{specDir}/{prefix}/{ticket-lower}-{short-name}.md` and follow
`../writing-a-spec.md`: how to keep it short, and the check it must pass.
The comments say what a section holds; delete each one when you fill the section in.

````markdown
---
title: <Feature name, as a verb in domain language>
ticket: <TICKET-ID>
status: draft        # draft | approved | built | superseded. Only the user sets approved.
superseded-by:       # set by /wf-close of the ticket that replaces this one
tier: medium         # medium | large
implementer: opus    # opus | sonnet. sonnet for routine, tightly specified tickets; see /wf-build.
implementer_effort: medium  # low | medium | high | xhigh. Raise only for high-stakes tickets.
bounded-context: <context>
---

# <Feature name>

## Intent
<!-- Who has what problem? Why now? What is different afterwards? 3 to 5 sentences: the business need, not the
     solution. -->
- **Who and what:** <who needs what, and what goes wrong for them today>
- **Why now:** <reason>
- **Outcome:** <what is different for them afterwards, and how we will see it>

## Decision
<!-- What do we do, and where does it live? First the approach, in a few short paragraphs; a sequence diagram only
     where the order of calls matters. The user decides the placement before the file plan is written. Anything the
     user might object to stands in Intent, Decision, Acceptance criteria or Scope. -->
<the approach>

- **Placement:** <extend `<aggregate>` | new aggregate root in `<package>` | new feature package | new service or
  bounded context>
- **Responsibility:** <what the owner is responsible for after this change, in one sentence>
- **Because:** <reason>
- **Downside:** <what gets worse or harder, and why that is acceptable>
- **Public interfaces:** <each one that changes, and who uses it; or none. The format stands in Interfaces and details>
- **Expected sizes:** <what can grow: typical and largest number, and what happens at the largest>
- **ADRs:** <`path`: the rule that binds this change; delete the line if none does>
- **Decided by:** <name>, <YYYY-MM-DD>

### Alternatives
<!-- What was the best alternative, and why did it lose? The rejected placement first. -->
- <the strongest other placement>: lost because <reason>
- <option>: lost because <reason>

### Assumptions
<!-- Optional. Only what is not proven. -->
- A1: <claim>. If wrong: <what happens>

<!-- Green is new, amber changed, grey unchanged, dashed red removed. One line above each diagram: what changes. -->
### C1 System context

### C2 Containers

### C3 Components

## Acceptance criteria
<!-- What do we see when it works, in concrete examples? What happens on failure? What must keep working?
     Behaviour stands only here. One observable behaviour each, with concrete values. Edge cases and failures are
     criteria too, so each has a test.
     Write them against the port, one for each invariant and one for redelivery. Say for each failure
     whether it is retryable or terminal. Write (manual) and how to look when no test can judge it. -->
- AC1: When <situation>, <what> shall <result>. Test: `<test class or file>`
- AC2: <edge case or failure>: <what happens>. Test: `<...>`
- Default: <what happens to any input or failure not listed>
- Unchanged: <what must keep working>

## Scope
<!-- What should the builder not do? When should it stop and ask? -->
- **Out of scope:** <what a helpful implementer might add and should not>
- **Stop if:** <what would show that the plan is wrong>

## Interfaces and details
<!-- Which exact formats, data and rollout steps can't be worked out from the code? Also how it works today, only
     what the builder needs. Name code, don't describe it.
     Name upstream and downstream systems and who owns them.
     A heading below that does not apply goes away. With nothing to say, the section holds `None.` -->
Discovery: <path, or none>. Earlier specs: <`<TICKET>` (`<path>`): superseded by this | changed: what | still holds; or none>

### Domain model
<!-- Optional. Only what is new or changes, and expensive to reverse. -->
- **Terms:** <term>: <definition in business terms>, not to be confused with <other term>
- **Aggregate:** `<Root>`: owns <children>; states `<A>` to `<B>`; identity from <who>; refers by id to <others>
- **Invariants:** I1: <rule that must hold atomically>
- **Transaction:** one <trigger>, one `<Aggregate>`, plus <outbox row>
- **Redelivery and order:** idempotency key <key>, stored in the same transaction; order <assumed | not assumed>
- **Authorisation:** <where it is enforced, on what>

### Interfaces
<!-- Only what is new or changed: ports in the domain's language, endpoints, events, stored formats, and the
     OpenAPI or AsyncAPI file that changes. A new port is an architectural decision.
     Give a sample of each output or message that someone else reads. Name existing code to reuse. -->

### Rollout
<!-- How does it get to production, and back? Required for large, else optional. Leave out a line that does not apply. -->
- **Order and migration:** <what is deployed or migrated first, and is the old version safe meanwhile>
- **Switch:** <feature flag, who turns it on>
- **Way back:** <how to undo it, and what happens to data written since>
- **Watch:** <the log, metric or alert that shows it works or fails>

## Chunks
<!-- Which files change, in which order, for which criterion? What else uses the names that change?
     One chunk is one reviewable commit that passes on its own, tests included. A File cell has the full
     path of every file, in backticks. Write `may change existing tests` in the Change cell where that
     is needed. -->
- **Impact:** <each name that is removed, renamed or redefined: where it is used, and chunk n or why it stays>

| Chunk | File | Change | For |
|-------|------|--------|-----|
| 1 | `path/to/file` | <concrete change> | AC1, AC2 |

Chunk notes: <which chunk needs which>

### Chunk progress
- [ ] Chunk 1: <one-line name>

## Open questions
<!-- This section and Gates go at the approval. -->
None

## Gates
- [ ] 1. Problem stated and agreed
- [ ] 2. Assumptions challenged
- [ ] 3. First design proposed by Claude, argued to a choice
- [ ] 4. Alternatives recorded
- [ ] 5. File-level plan and acceptance criteria, spec check passes
- [ ] 6. Goldfish clean (large: critic clean too)
- [ ] 7. Architecture decision made by the user

## As-built
````
