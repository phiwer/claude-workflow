# Critic lenses

For medium and large tier, the general critic can be joined by up to two of the lens critics below,
and by the project's own (see "Project lenses"). A lens narrows what a critic checks; it is not a
persona. Pick lenses only for risks the design actually has (the Signals in `tiers.md`), propose
them to the user, and add them only on confirmation.

Dispatch each lens critic with the doc path, the lens name and its checklist copied verbatim
from its file. Nothing else: no summary, no hints about what you suspect.

A project agent from `.claude/agents/` may replace a lens when it covers the same risk (e.g. a
security agent for the security lens); give it the same brief.

## security

Use when: authentication, authorization, secrets, personal data, money, or input from outside
the trust boundary.

- Every new entry point: who can call it, and where is that enforced?
- Every new read path: can it return data the caller must not see (other tenants, other users)?
- Untrusted input reaching queries, file paths, shell commands, templates or deserializers.
- Secrets or personal data in logs, errors, events, URLs or caches.
- Failure modes that fail open instead of closed.

## data

Use when: schema changes, migrations, deletes, backfills, or a change in what is persisted.

- Is the migration safe on the real data volume, and while old code is still running?
- Can it be rolled back, and what happens to data written after the migration?
- Every write: idempotent on retry? Inside which transaction boundary?
- Existing rows that don't match the new assumptions (nulls, duplicates, legacy values).
- Anything deleted or overwritten that cannot be recovered.

## api

Use when: a public, cross-team or externally consumed interface changes (HTTP, events,
messages, shared libraries).

- Is every change backward compatible for existing consumers? If not, what is the transition?
- Field semantics, not only shape: units, nullability, ordering, error codes.
- Versioning and deprecation: who has to change, and in what order are things deployed?
- Event or message consumers that replay old messages against new code.

## concurrency

Use when: shared mutable state, parallel workers, retries, scheduled jobs, or ordering
assumptions.

- Two instances running the same thing at once: what breaks?
- Race windows between read and write; lost updates; check-then-act.
- Retries and redelivery: duplicate effects, ordering changes.
- Timeouts and partial failure in the middle of a multi-step operation.

## ddd-hexagonal

Use when: a domain model, aggregates, ports or messaging change, in a backend built with
Domain-Driven Design and a hexagonal (ports and adapters) architecture.

- New terms, or terms that are easily confused: is each defined in business terms, and which
  synonyms must not appear?
- Which aggregate owns each new state or rule? What identifies it, which states can it be in, and
  what is referenced by id only?
- What are its invariants, and which of them must hold atomically?
- One transaction per what? Does it change one aggregate only, and is an outbox row part of it?
- Redelivery: what is the idempotency key, and is it stored in the same transaction as the change?
- Is ordering assumed? If not, what does correctness rest on instead?
- Where is authorisation enforced, and on what?
- New ports: is each one needed, is its signature given, and does it speak the domain's language
  while the adapter translates?
- Failure semantics: is there a default (retryable or terminal), is every exception to it named, and
  what happens to an inbound value that cannot be mapped?
- Is there a criterion written as a scenario against a port for the happy path, for each invariant
  and for redelivery?

## frontend

Use when: screens, components or client state change.

- Every screen or component that loads or submits data: what does the user see in each state
  (loading, empty, error on load or save, partial data, success), and how is that state reached?
- Is the copy of each state written out?
- Components: which are reused and which are new, and does each live where the project's rules on
  sharing and imports want it?
- Where does each piece of state live, and which one is the source of truth? What triggers a fetch,
  what is cached, and what happens to stale data after a save?
- Backend contract: does each endpoint exist today, where do its types come from, and what does the
  UI show for each error? What happens until a missing endpoint lands?
- Routing: new or changed routes, deep links, back and refresh. Who may see the page, and what does
  someone without access see?
- Translations: which keys are new or changed, where are they registered, and who adds texts that
  live outside the repo?
- Accessibility: keyboard path, focus after open, close, submit and error, labels, and announcements
  of async results. Right-to-left: does the styling use logical properties?
- Which criteria does a person check in a browser, with which route and role, and what do they click
  to see each state?

## Project lenses

A project can keep lenses of its own in a file named by `lensFile` in
`.claude/workflow/project-config.json`, a path from the repo root. It has the same form as this file:
each lens is a `## <name>` heading with a "Use when:" line and a checklist.

Project lenses do not count against the limit of two. Propose every one whose "Use when" fits the
design; the user confirms each. Copy the checklist into the brief, as for a bundled lens: the critic
never reads the project's file itself.
