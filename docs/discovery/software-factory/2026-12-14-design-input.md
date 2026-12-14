# Software factory: design input

Dec 14, 2026 · @Philip

## Core principle

Only a human creates public structure. The LLM works inside that structure, and deterministic gates sit between the two.

| Party | Owns |
| --- | --- |
| Human (architect or developer) | Public types, packages, dependency edges, aggregate roots, the business need, approval of the contract |
| LLM | Method bodies, private members, drafts of the contract artifacts, fixes for review findings |
| Deterministic gates | Pass or fail on every rule. No LLM decides whether a gate passes |

The LLM may propose a structural change through escalation. It never decides one.

The reason for this split is that a software factory is not yet trusted to make architectural decisions. The developer or architect sets the classes, the architecture and the constraints. The LLM is then guided to a good-enough solution by deterministic checks, not by prose rules.

## What is decided and what is proposed

This document summarises a design discussion. Items fall into three groups, and the build should treat them differently.

**Decided by Philip**

- Architectural decisions stay with the developer or architect.
- Enforcement of architectural rules is deterministic (ArchUnit or similar), not probabilistic.
- The business need is an input to the pipeline. It is required when a change adds a method to an application interface, and it is annotated on that method.
- Code metrics are required, to show where the codebase stands over time.
- Stale needs are recorded as a known gap.
- Which model fills each role is configurable. Two models from different vendors is the ideal, not a requirement.

**Proposed in discussion, not yet confirmed**

- The routing tiers 0, 1 and 2.
- The three contract artifacts: skeleton, constraints file, generated ArchUnit tests.
- The skeleton lock: the build may not add public types, packages or dependency edges.
- The adversarial review by a second model.
- The escalation flow and the change request format.
- The rule ratchet with a frozen baseline.
- The refactoring contract.
- The specific metric set and tools.
- Library and naming choices: jMolecules annotations, a `@UseCase` annotation, OpenRewrite.

**Open**

Open decisions are listed under Known gaps and open decisions.

## Pipeline

A feature moves through five stages. Each step has one owner: a human, the LLM, or a deterministic gate. The same flow is drawn as swimlanes on the [whiteboard](https://claude.ai/artifact/JTRNDEmd7SKMGVfo73nTDm).

| Stage | Step | Owner | What happens |
| --- | --- | --- | --- |
| 0 Route | Classify | Gate | A script classifies the change by what it touches and assigns tier 0, 1 or 2 |
| 1 Contract | State the need | Human | Actor, need, why, outcome, non-goals. Required only when the change adds a method to an application interface |
| 1 Contract | Sketch | Human | Classes, aggregate boundaries, constraints such as collection sizes and performance limits |
| 1 Contract | Draft | LLM (builder) | Turns the sketch into a skeleton, a constraints file and ArchUnit tests |
| 1 Contract | Structure check | Gate | `validate_gate.py` checks the draft is well-formed and that need-to-spec links resolve |
| 1 Contract | Attack | LLM (reviewer) | Reviews the draft against the whole repo and returns findings. Advisory only |
| 1 Contract | Approve | Human | Approves the contract |
| 1 Contract | Lock | Gate | The approved contract is write-locked. The build cannot edit it |
| 2 Build | Implement | LLM (builder) | Fills in method bodies headless, looping on gate failures until green |
| 2 Build | Gates | Gate | Compile, tests, ArchUnit, size caps, query budgets. Failures return as structured repair orders |
| 3 Escalate | Change request | LLM | Stops when not green after X iterations, or when it needs structure the skeleton lacks. States the blocking rule, what it tried and two options |
| 3 Escalate | Decide | Human | Decides on the request and amends the contract. The build resumes |
| 4 Review | Architecture diff | Gate | Lists new public types, packages and dependency edges against the contract |
| 4 Review | Independent review | LLM | The reviewer reviews the diff. The builder fixes HIGH findings |
| 4 Review | PR review | Human | Developer reviews. The architect is required if the architecture diff is not empty |

### Routing tiers

| Tier | Change | Who decides structure |
| --- | --- | --- |
| 0 | Inside existing types, no new public surface | Nobody. Skip to Build |
| 1 | New types in an existing package or aggregate | Developer approves the skeleton |
| 2 | New aggregate root, package or cross-context dependency | Architect authors the contract |

For a tier 2 change the architect may write the skeleton by hand and let the LLM generate only the constraint checks and tests.

## Model roles

The pipeline names roles, not vendors. Which model fills each role is set in configuration, and no script or skill hard-codes a vendor.

| Role | Used in | Needs |
| --- | --- | --- |
| Discovery | Mapping the current state before the sketch | Enough context for the affected area, ideally the whole repo |
| Builder | Drafting the contract, implementing, fixing review findings | Reliable multi-file edits and tool use |
| Reviewer | Attacking the draft contract, reviewing the diff | Enough context to check the change against the repo |
| Maintenance | Scheduled sweeps | Same as discovery |

```yaml
models:
  discovery:   { provider: <vendor>, model: <model id> }
  builder:     { provider: <vendor>, model: <model id> }
  reviewer:    { provider: <vendor>, model: <model id> }
  maintenance: { provider: <vendor>, model: <model id> }
```

- **Ideal setup:** the reviewer comes from a different vendor than the builder, so neither model family grades its own work.
- **Same vendor or same model is allowed.** The reviewer then still runs in a fresh context, with an adversarial prompt and without the builder's transcript.
- **The run records which setup was used,** so a same-model review is visible in the PR and not mistaken for an independent one.

The role table and the config shape are proposals. That roles are configurable is decided.

## Contract artifacts

The Draft step is a translation. The human sketch is prose and diagrams, which nothing can check, so the LLM turns it into three artifacts a build can fail against. The LLM adds no decisions of its own. The examples use an invented "report subscription" feature.

### Skeleton

The skeleton is compiling Java with the structure decided and the behaviour left out: packages, public types, signatures, building-block annotations and empty bodies.

```java
@AggregateRoot @Entity
public class Subscription {
    @Identity private SubscriptionId id;
    private ReportTemplateId templateId;   // reference by id, not by object
    public void pause() { throw new UnsupportedOperationException(); }
    public boolean isDue(LocalDate today) { throw new UnsupportedOperationException(); }
}
```

- The compiler checks it, so it is unambiguous.
- It is reviewed as a normal diff.
- It is what the build is locked against. The LLM may fill in bodies and add private members. It may not add public types, packages or dependencies.
- The annotations mark which classes are aggregate roots and value objects, which the codebase does not mark today.

### Constraints file

The constraints file holds what type signatures cannot express: sizes, volumes and performance budgets.

```yaml
aggregates:
  Subscription:
    collections:
      recipients: { max: 50 }        # bounded, may stay inside the aggregate
      deliveries: { max: unbounded } # so it must be its own aggregate
use_cases:
  pauseSubscription: { max_queries: 3 }
  listDueSubscriptions: { max_queries: 2, dataset: 10_000 }
```

Each line must map to a generated check, or be flagged as unenforced.

- A collection bound becomes a structural rule plus test data seeded at that size.
- A query budget becomes a Hibernate statistics assertion on that use case.

### ArchUnit tests

- **Standing rules** come from the team's ADRs: command-query separation, references between aggregates by id, access through repositories, unbounded lists as their own aggregate.
- **Feature-specific rules** are generated from the skeleton and constraints, for example which packages the feature may depend on.

The "no new public types" lock does not need ArchUnit. A script that diffs the public surface against the approved skeleton is simpler.

### Adversarial review

The reviewer model, with the whole repo in context, tries to break the draft before the human reviews it. It checks five things:

1. **Fidelity:** did the draft add, drop or reinterpret anything from the sketch?
2. **Fit with the repo:** does a new type duplicate an existing one, or couple to another context?
3. **Vacuous gates:** would each test fail on a real violation, and does every constraint have a check?
4. **Unanswered cases:** what does the sketch not decide? These return to the human as questions.
5. **Need:** does the design serve the stated need, or is it more than the need requires?

The output is a findings list. It is probabilistic, so it advises and the human decides.

## Business need

A change that adds a method to an application interface must state the business need it serves. Without it the code is a solution to an unknown problem, and the gates check structure only.

The existing wf-design gate 1 ("Problem stated") already captures what is wrong or missing and for whom. The missing piece is carrying that need onto the code.

### Content of the need

- **Actor:** who has the need.
- **Need:** what they cannot do today.
- **Why:** what it costs them, or what triggers the work now.
- **Outcome:** how to tell it worked.
- **Non-goals:** what the change deliberately does not solve.

### Annotation on the application-interface method

The annotation is short and points to the spec for the full reasoning. It sits on the method, so one interface can carry several needs.

```java
public interface SubscriptionService {
    /** HR admins must stop deliveries during a payroll freeze without losing the schedule. */
    @UseCase(actor = "HR admin", spec = "docs/specs/report-subscriptions.md#pause")
    void pause(PauseSubscriptionCommand command);
}
```

### Deterministic checks

- **Presence:** a new method on an application-layer interface without the annotation fails. The architecture diff already lists new public methods, so the trigger is mechanical.
- **Link integrity:** a `spec` reference that does not resolve to a real section fails.

Changes inside existing use cases are exempt, because they add no application-interface method.

### Where the need is used

- **Acceptance tests:** the outcome becomes the write-locked behavioural tests.
- **Adversarial review:** the reviewer checks the design against the need.
- **Build loop:** the LLM reads the need next to the skeleton, for choices the gates do not constrain.
- **Escalation:** a change request can argue from the need.
- **Background sweeps:** a use case whose need is gone is a dead-code candidate.

## validate\_gate.py

`validate_gate.py` is the planned deterministic conversion of `gates.md` and `tiers.md` in wf-design. It does not exist yet. Each of the six gates has a part a script can verify and a part that needs judgment. The script takes the first part. The goldfish, the critic and the human keep the second.

| Gate | Script checks | Stays with judgment |
| --- | --- | --- |
| 1 Problem stated | The Problem section exists and has 3 to 5 sentences | Whether it is a solution in disguise |
| 2 Assumptions challenged | Every assumption has a status of verified, accepted or removed. Each verified one cites a file path that exists | Whether the cited code supports the assumption |
| 3 First design argued | A Plan section exists. Any Mermaid diagram parses with `mmdc` | Whether anything was argued |
| 4 Alternatives recorded | At least one option under Alternatives, each with a reason it lost | Whether the options are strawmen |
| 5 File-level plan | See the list below | Whether the chunks are cut in the right place |
| 6 Goldfish clean | A goldfish record exists, the round count is within the tier cap, leftovers are under Open questions | Whether the goldfish was given extra context |

### Gate 5 checks

- **Paths are complete:** every File cell holds backticked, repo-relative paths with no abbreviations.
- **Paths are real:** files marked changed or deleted exist. Files marked created do not.
- **No vague entries:** phrases like "as needed" in the Change column fail.
- **Chunks are verifiable:** each chunk has a Verification entry, and dependencies point to chunk numbers that exist.
- **Tests are included:** each chunk lists at least one test file.

### Tier checks

- The tier is declared in the frontmatter as small, medium or large.
- The gates required for that tier are ticked: 1, 3, 4 and 5 for medium, all six for large.
- Round caps hold: at most 2 goldfish rounds for medium, 3 goldfish and 2 critic rounds for large.
- `status: approved` is rejected while any required gate is unticked.

### Contract checks

- The skeleton compiles.
- Every line in the constraints file maps to a named check, or is flagged as unenforced.
- Every need-to-spec link resolves to a real section.
- Every new application-interface method carries its need annotation.

### Failure output

A failure returns as a repair order the LLM can act on.

```json
{"gate": 5, "rule": "path_complete", "chunk": 2,
 "found": ".../SubscriptionRepository.java",
 "fix": "Write the full repo-relative path in backticks."}
```

The script proves the document is well-formed, not that the design is good. The "faked when" tests in `gates.md` stay with a fresh-context reviewer.

## Contract for refactoring and model changes

For a change that alters structure but not behaviour, the contract inverts: behaviour is held constant and structure is what changes.

|  | Feature | Refactoring or model change |
| --- | --- | --- |
| Held constant | The skeleton | Behaviour and the public surface |
| Allowed to change | Method bodies | Types, packages, dependencies, schema |
| Proof of success | New acceptance tests pass | Existing tests pass unchanged and the target structure is reached |
| Need annotation | Required for a new application method | None, since no application method is added |

### Contents

1. **Behaviour lock.** Tests at the application-interface level are write-locked and must pass untouched. Application interfaces, the API (`oasdiff`) and published events may not change.
2. **Coverage precondition.** If the affected area is thinly tested, characterization tests are written and approved first, then locked. Mutation testing on that area is a suitable gate.
3. **Target structure.** A before-and-after map: types added, removed, moved or split, plus the dependency rules that should hold afterwards. The architect owns it, so it routes as tier 2.
4. **Migration plan.** The aggregates are the Hibernate entities, so a model change usually means a schema change. The contract needs the migration steps, a data-preservation check on a seeded dataset and a rollback path.
5. **Expected metric movement.** The contract names what should improve, for example "edges from A to B drop to zero". The metric is the acceptance criterion, because behaviour cannot be.
6. **Unchanged performance budgets.** Query counts per use case are compared before and after.
7. **Steps that each stay green.** Each chunk leaves the build passing, matching wf-design gate 5.

### Mechanical moves

Unit tests below the application layer reference the classes being moved, so they cannot stay write-locked. The preferred handling is a deterministic refactoring tool such as OpenRewrite for renames and relocations, so the LLM never edits a test for mechanical reasons. The weaker alternative is to allow LLM edits to those tests and check that assertions are untouched.

### Link to the rule ratchet

Many refactorings are the burn-down of a frozen ArchUnit baseline. The rule is then the target structure, and the shrinking violation count is the metric.

## Background agent jobs

Besides feature builds, a factory runs event-driven jobs that react to something breaking or arriving, and scheduled jobs that sweep for decay. Every job opens a PR or an issue. None changes anything directly.

| Job | Trigger | Output | Approves |
| --- | --- | --- | --- |
| Rule ratchet: one ArchUnit rule proposed from ADRs and recurring review comments, with the current violation count | Scheduled | Rule with a frozen baseline (`FreezingArchRule`), then burn-down PRs | Architect |
| Drift, dead-code and duplication sweep | Scheduled | In-contract findings: PR. Structural findings: proposal | Developer, or architect if structural |
| Metrics snapshot | Every merge | Metrics file in the repo, plus an alert on a worsening trend | Nobody. Alerts go to the architect |
| CVE scan, flaky-test detection, test-gap filling | Scheduled | Small PRs | Developer |
| Spec-versus-code drift | Scheduled | Issue | Developer |
| CI failure triage | CI fails | Fix PR | Developer |
| Dependency update repair | A version-bump PR breaks | Fix on the bump PR | Developer |
| Docs and changelog sync | Merge | PR | Developer |
| Factory self-improvement: prompt, skill and rule updates mined from review feedback and failures | Scheduled | PR against the plugin | Architect |
| Cost and usage report | Scheduled | Report from `record-token-usage.py` | Nobody |

For dependency updates, a deterministic bot such as Renovate does the version bumps. The agent only repairs the bumps that break.

## Metrics

Code metrics are required. A gate shows that one change is acceptable. Only a trend shows whether the factory is slowly degrading the codebase.

| Metric | Question it answers | Tooling |
| --- | --- | --- |
| Dependency edges and cycles between packages | Is a web of dependencies forming? | ArchUnit slices and its metrics library |
| Class size, methods per aggregate, cohesion (LCOM) | Are responsibilities piling up in one place? This is the SRP proxy | PMD, jPeek |
| Share of complexity in functions above a threshold | Is logic concentrating in a few big methods? | PMD or SonarQube |
| Duplication ratio | Is the LLM re-implementing what exists? | PMD copy-paste detector |
| Change coupling: packages that change together | How many places does one feature touch? | `git log` script or code-maat |
| Iterations to green, tokens and escalations per build | Is the codebase getting harder for the LLM? | `record-token-usage.py` and the runner's logs |

### How to run them

- Take a baseline before the factory starts, so later changes can be attributed.
- Snapshot on every merge into a file in the repo.
- Report per package, not as global averages.
- Tag agent-written commits so they can be compared with human-written ones.

### Gate or trend

Only the first row is a ratchet: no new cycles, and no new edges outside the contract. The rest are trends with alerts.

An LLM will game any metric it is gated on. A hard cap on method complexity, for example, produces one method split into five meaningless ones.

## Known gaps and open decisions

### Known gaps

- **Stale needs.** A change that alters what an existing application method does for the business, without changing its signature, passes every gate. Only PR review can catch that the annotated need no longer matches.
- **Gates prove form, not truth.** They show an annotation exists and links somewhere, and that a design doc is well-formed. They cannot show the need is real or the design is good.
- **Untested behaviour in refactorings.** The behaviour lock protects only what the tests observe.
- **Locked-skeleton gaming.** A locked skeleton pushes the LLM to stuff logic into the allowed classes. Size trends and a cheap escalation path are the counterweight.
- **SRP is not deterministically checkable.** Size, fan-out and cohesion metrics catch symptoms only. The skeleton lock covers it by construction, because only humans create types.
- **Architect as bottleneck.** Per-feature structural contracts are more hands-on than the public factory examples. That is the price of code humans can still read and own.
- **Cross-model review.** The claim that a different vendor catches more is plausible but mostly anecdotal. A fresh context with an adversarial prompt may matter more than which model runs it.

### Open decisions

- [ ] The iteration limit X before the build escalates.
- [ ] How to mark DDD building blocks in code. jMolecules annotations are proposed.
- [ ] The name and fields of the need annotation. `@UseCase(actor, spec)` is proposed.
- [ ] The format of the constraints file.
- [ ] How routing tiers 0, 1 and 2 relate to the existing small, medium and large tiers in `tiers.md`. The first is by structural impact, the second by risk and blast radius.
- [ ] Whether size and complexity caps are build gates or trends only. The original brief lists them as gates. The gaming risk argues for trends.
- [ ] Alert thresholds for the trend metrics.
- [ ] Whether mechanical refactoring moves go through OpenRewrite.
- [ ] The subscription, credit and quota assumptions in the original brief were not verified in this discussion.

## Evidence and sources

Agent-written code degrades over repeated extension, and the published factories handle that by preventing the dependency web from forming, not by coping with it afterwards. Most sources below were read as search excerpts, not in full. The Thoughtworks memo was read through a fetched summary.

### Code degrades under iteration

- [SlopCodeBench](https://arxiv.org/abs/2603.24755) (NeurIPS 2026): agents repeatedly extend their own code. Structural erosion rose in 77% of runs and verbosity in 75.5% across 15 agents. Human repositories stayed flat. Prompting for quality improved the start but did not stop the decline.
- [Speed at the Cost of Quality](https://arxiv.org/abs/2511.04427) (Carnegie Mellon, MSR 2026): Cursor adoption gave a large but transient velocity gain and a persistent rise in static-analysis warnings and complexity, which then drove a slowdown.
- [AI IDEs or Autonomous Agents?](https://arxiv.org/abs/2601.13597): after agent adoption, warnings rose about 18% and cognitive complexity about 39%, persistently.
- [Anthropic's C compiler](https://www.anthropic.com/engineering/building-c-compiler): near the end, new features kept breaking existing ones. The fix was CI with stricter enforcement, plus an agent assigned to merging duplicate code.

### How published factories work

| Factory | Human input | How complexity is handled |
| --- | --- | --- |
| [StrongDM](https://factory.strongdm.ai/) ([review](https://simonwillison.net/2026/Feb/7/software-factory)) | Specs and scenarios. No human reads code | Not handled. Behaviour is validated against scenarios and clones of third-party services |
| [OpenAI](https://openai.com/index/harness-engineering/) ([Thoughtworks memo](https://www.martinfowler.com/articles/exploring-gen-ai/harness-engineering-memo.html)) | Task-level prompts | Architecture encoded once for the whole repo, enforced by custom linters and structural tests, plus periodic cleanup agents |
| [Stripe Minions](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents) ([part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2)) | One-shot tasks | Small tasks on a mature codebase, workflows mixing deterministic steps with agent loops, human review of every PR |

None of these uses a per-feature structural contract. The closest is OpenAI's standing harness. The evidence overall is self-reported, mostly greenfield and under two years old.

### Background jobs and repair orders

- [Elastic](https://www.elastic.co/search-labs/blog/ci-pipelines-claude-ai-agent): Renovate does dependency bumps, and an agent fixes the PRs that break.
- [GitHub agentic workflows](https://github.github.com/gh-aw/blog/2026-01-13-meet-the-workflows-quality-hygiene/): a CI failure agent had 9 of 13 proposed PRs merged.
- [archfit](https://pkg.go.dev/github.com/alexei-led/archfit): deterministic architecture gates that hand the agent a structured repair task. Its optional LLM features never decide whether a gate passes.
