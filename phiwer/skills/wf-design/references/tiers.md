# Tiers

Size by risk and blast radius, not by lines of code. A two-line change to an auth check can
be large; a new 500-line self-contained module can be medium. Propose a tier with a one-line
reason; the user confirms or overrides.

A tier in the roadmap is a proposal: read what the ticket asks for, and size that. A ticket that names more than three
things to do, or changes more than four files, is proposed as medium or as two tickets. Tests, documentation of the
change, the version and the roadmap do not count. The user may still choose small.

## Small

Typical: a bug fix with a clear cause, a config change, a local refactor, anything touching at
most four files where the right approach is obvious and easy to revert.

Requires: no doc. State which files you will change and why, then proceed. Before the commit, what was done is compared with what the
ticket asks for, and the tokens are recorded. The rules in CLAUDE.md, the
guardrails and the pull request still apply (`/wf-design` Step 2). One code review before the commit is offered when more than
two files change, tests not counted, or a risky path is touched. It runs only if the user says yes.

Escalate to medium if you discover the change touches more than expected, involves a decision
the user would want a say in, needs a new aggregate, component, feature package or service, or the "obvious" approach turns out to have alternatives.

## Medium

Typical: a feature within one module or service, a change to an internal interface, anything
where there are real design choices but limited impact outside the team's own code.

Requires: design doc with C4 diagrams; gates 1, 3, 4, 5, 6 and 7; gate 2 in light form (a short
list of what is not proven, or none). The goldfish always reads the doc. The critic is optional, and decided before the first round:
recommend it when the design has a risk that a fresh reader of the text would miss, and the user decides.

## Large

Typical: changes to public or cross-team APIs, data models or migrations, security or
privacy-sensitive paths, new services, anything hard to revert or with other teams depending
on it.

Requires: all seven gates in full, C4 diagrams included, and `### Rollout` in Interfaces and details. The goldfish and the critic always read the doc. Up to
two lens critics may join them when the design has matching risks and the user agrees (`critic-lenses.md`).
Suggest human review of the doc by a colleague before approval where one is available.

How a design is reviewed, and when that ends: `/wf-design` Step 5.

## Signals

Push toward larger when: the change is hard to roll back; other teams or external clients
consume the interface; data is migrated or deleted; there is a security, privacy or money
path; you had to read many files to understand the area; the user is unsure what they want.

Push toward smaller when: the change is local, reversible and well-tested; there is an
established pattern in the codebase to follow; the user has already made the design decisions.
