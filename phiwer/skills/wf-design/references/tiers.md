# Tiers

Size by risk and blast radius, not by lines of code. A two-line change to an auth check can
be large; a new 500-line self-contained module can be medium. Propose a tier with a one-line
reason; the user confirms or overrides.

A tier in the roadmap is a proposal: read what the ticket asks for, and size that. A ticket that names more than three
things to do, or changes more than four files, is proposed as medium or as two tickets. Tests, documentation of the
change, the version and the roadmap do not count. The user may still choose small.

## The plan

Ask once (AskUserQuestion, header "Ticket plan"), with the whole plan and its reasons in the question:

- **Tier:** small, medium or large.
- **Branch:** on the default branch, a new one for the ticket, named by the project's rules, else `{ticket-lower}`. There is
  nothing to choose on another branch, or for medium and large with `worktreesEnabled`: say where the work goes.
- **Readers:** for medium, the goldfish alone or with the critic, and the risk that is the reason. For large, both. For small,
  none.

The options are "Go on with this plan", first and recommended, and "Change a part". For a change, ask in one more call which
tier, branch or readers it should be, then go on without asking for the plan again. When the doc is created, put the readers on its
line of gate 6, so that a later session knows them: `next: first round, goldfish and critic`.

## What is asked

A medium design in which the user takes every proposal has five questions, each one AskUserQuestion call:

1. **The plan**, above.
2. **The problem**, with the wording of Intent and the assumptions that you can't verify.
3. **The placement** (gate 7).
4. **The approval**, with the implementer in its text.
5. **The pull request**, after the approval, because a push may need the user at the keyboard.

More come only from what the readers found, an answer that leaves the problem open, or a new risk. Don't ask the user to confirm
what follows from an earlier answer.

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
list of what is not proven, or none). The goldfish always reads the doc. The critic is optional, and proposed in the plan, not just before the first round:
recommend it when the ticket has a risk that a fresh reader of the text would miss, and the user decides.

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
