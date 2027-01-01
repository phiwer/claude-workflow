---
title: Which sections a spec should have
slug: spec-sections
status: concluded
date: 2027-01-01
previous:
---

# Which sections a spec should have

A *spec* is the written plan for one change. Claude drafts it with a developer, the developer approves it, and Claude then builds from it.
A *ticket* is one such change; those of this project are numbered CW-1, CW-2 and so on, and the open ones are listed in `ROADMAP.md`. Medium and large tickets
get a spec, small ones don't. A *chunk* is one step of a build, which ends in one commit.

## 1. Summary
Approving a spec takes too long. Today's format has up to 15 sections, and what the developer has to decide on is spread among text that only the
builder needs. The proposal is seven sections in two parts. The developer reads the first four to approve: what we want, what we decided, how we will
see that it works, and what is out of bounds. The rest stays in the same file for the builder, and the results are added at the end. The list is based
on eleven other formats and on published studies. No study shows that it gives better code; the expected gain is the developer's time.
The direction is decided; the work is one ticket, CW-13.

## 2. Problem and opportunity
- **Who:** the developer who approves each spec. Their main complaint is that a spec is too long to review.
- **What goes wrong:** the seven finished specs CW-3 to CW-9 have 2,300 to 5,400 words each. In the two that were checked closely (CW-7 and CW-8), the same behaviour
  stands in Plan, again in Interfaces and again in the acceptance criteria.
- **Others see it too:** reviewers of Spec Kit and Kiro, two other tools that write specs for AI, call their files repetitive and tedious to review [12]. One developer needed 3.5 hours to review the
  Markdown for 689 lines of code [13]. That is one person and an older version.
- **Today's sections:** Problem, Context (with Assumptions), Architecture decision, C4 diagrams, Plan (with Alternatives), Interfaces, Rollout, Acceptance criteria,
  Boundaries (Impact, Out of scope, Stop if), Implementation, Open questions, Gates and As-built; closing a ticket adds Retrospective and Token Usage. That makes 15.
  The templates for backend domain models and for frontends add one and three more.
- **Why now:** CW-9 made the list of sections binding, with one definition that a check enforces. The list can now be changed in one place.

## 3. Actors and systems
- **Developer:** approves the spec. Does not read the list of chunks. The *maintainer* of this workflow, who made the decisions in section 8, is also its main developer.
- **Builder:** a fresh Claude session for each chunk, which knows only the spec and the code.
- **Reviewers:** Claude sessions that read the spec before the approval (the *critic* judges the design; always for large tickets, for medium ones when the developer wants it) and compare the code with it afterwards.
- **Checks:** scripts that refuse a spec with missing or unknown sections.

## 4. Today and proposed

![Reading a spec, today and proposed](2027-01-01-workflow.svg)

[PNG](2027-01-01-workflow.png) · [source](2027-01-01-workflow.mmd)

The colours show what happens to each step: a step marked Removed or Changed under Today is one that goes or changes. The critic exists today; only its check is new.

The developer reads part 1 and can stop there. Nothing that the builder needs is cut to save words.

| | Section | Questions it answers | Replaces |
|---|---|---|---|
| **Part 1: to approve** | 1. Intent | Who has what problem? Why now? What is different afterwards? | Problem |
| | 2. Decision | What do we do, and where does it live? What was the best alternative, and why did it lose? What is the downside? What do we assume without proof? Which public interfaces change? With the C4 diagrams C1, C2 and C3. | Architecture decision, C4 diagrams, Plan, Alternatives, Assumptions |
| | 3. Acceptance criteria | What do we see when it works, in concrete examples? What happens on failure? What must keep working? | Acceptance criteria |
| | 4. Scope | What should the builder not do? When should it stop and ask? | Boundaries, without Impact |
| **Part 2: for the builder** | 5. Interfaces and details | Which exact formats, data and rollout steps can't be worked out from the code? | Context, Interfaces, Rollout, and the domain and frontend sections |
| | 6. Chunks | Which files change, in which order, for which criterion? What else uses the names that change? | Implementation, Impact |
| **Afterwards** | 7. As-built | What turned out differently? What did we learn? | As-built, Retrospective |

*C4 diagrams* show a system at three levels: its surroundings (C1), its large parts (C2), and the components in one part (C3).

All seven sections are in every spec, medium or large. Decision names a public interface that changes, so that the developer can object; its exact format stands in part 2.

Two rules keep it short and honest:
- **Each fact has one home.** Behaviour stands only in the acceptance criteria, reasons only in Decision, exact formats only in Interfaces and details.
- **Nothing to object to is hidden.** Anything the developer might disagree with stands in part 1. The critic checks this, where one is used.

## 5. Scope
**In scope:** the list of sections and the questions each one answers; the three templates; the checks, skills and agents that know the section names.

**Out of scope:** the structure of architecture decision records (ADRs) and of discoveries; rewriting finished specs; how a spec is reviewed.

## 6. How it works
- **While drafting,** a spec may also have Open questions and Gates (the checklist of the planning). Both go at the approval.
- **The token table and the `updated` date go.** The table shows what the AI work on the ticket used. Nobody uses either of them later, except for an interrupted close (section 9), and a separate file for each ticket (the token ledger) has the same numbers.
- **Finished specs keep their old sections** and are marked `structure: legacy`, which the check already accepts.
- **Lessons** keep a fixed `### Retrospective` heading inside As-built, because closing a ticket searches earlier ones for repeated mistakes.

## 7. What changes in the system

![What knows the sections of a spec](2027-01-01-system-map.svg)

[PNG](2027-01-01-system-map.png) · [source](2027-01-01-system-map.mmd)

In plain words: the instructions for Claude, the templates and the checking scripts all refer to sections by their names. They have to change together, or a check refuses what
Claude has just written. The diagram shows the kinds of parts; the list has the places, for engineers.

- `phiwer/scripts/check-docs.py:29`: `SPEC_SECTIONS`, the one definition of names, order and when each is required. An unknown name is refused, also in the archive.
- `phiwer/scripts/check-spec.py:55-104`: looks inside Architecture decision, C4 diagrams, Boundaries and Implementation, and counts the words.
- `phiwer/scripts/run-guardrails.py:397`: needs the heading `## Implementation` and its table. `phiwer/scripts/ticket.py:128`: reads `### Chunk progress` below it.
- `phiwer/scripts/c4-section.py:11`: prints the section "C4 diagrams" for a pull request.
- `phiwer/scripts/record-token-usage.py:543`: writes the token table into the spec.
- `phiwer/skills/wf-close/SKILL.md:104`: writes Retrospective as a section of its own.
- `phiwer/agents/implementer.md:64`, `phiwer/agents/code-reviewer.md:36` and `phiwer/agents/critic.md:42`: name the Architecture decision section.
- `phiwer/skills/wf-build/SKILL.md:100` and `phiwer/skills/wf-init/SKILL.md:60`: name Chunk progress. `archive-spec.py` only uses the check, and stays.
- The templates in `phiwer/skills/wf-design/references/templates/`, `writing-a-spec.md`, `gates.md`, `c4.md`, `pull-request.md` and `README.md`.

## 8. Decisions and alternatives
Decided by the maintainer on 2027-01-01:
- **Start from scratch** with the list. Lost: only cutting and merging today's sections.
- **Two parts in one file.** The maintainer doesn't read the chunks, but wants them and the interfaces kept, because they help the builder. Lost: leaving out the
  file-level plan, as BMAD does [4].
- **Finished specs keep their old structure.** Lost: rewriting them.
- **All three C4 levels, C1 to C3, in every medium and large spec.** Lost: only the levels that change, which CW-13 in the roadmap suggests.

Proposed by Claude, and not objected to: the seven names and their order, the two rules in section 4, and what goes in section 6.

### What other formats ask

| Question | Human formats (Google [6], Rust [7], Kubernetes [8], Python [9], Shape Up [10], MADR [11]) | AI frameworks (Spec Kit [1], OpenSpec [2], Kiro [3], BMAD [4], Agent OS [5]) |
|---|---|---|
| What problem, what do we want? | 6 of 6 | 4 of 5 |
| What is the solution? | 6 of 6 | 4 of 5, mostly in a file of its own |
| What else was considered? | 5 of 6 | OpenSpec, inside its decisions |
| What are the downsides or risks? | 4 of 6 | OpenSpec |
| What are we not doing? | 3 of 6 | 2 of 5 |
| What must it do, and how is that tested? | rarely a header | 4 of 5 |
| Which tasks? | none | 4 of 5 |

Why they have these headers, in their own words where a reason is given:
- **Alternatives:** Google calls it one of the most important sections, since it shows why the choice is best for the goals [6]. Python keeps rejected ideas so that they don't come back [9].
- **Downsides:** Rust asks "Why should we *not* do this?" [7]. Our format has no such question today.
- **Non-goals:** they help "to focus discussion and make progress" [8].
- **Decision first:** MADR puts the outcome before the detailed pros and cons, so that the key point is seen early [11].
- **Testable requirements:** OpenSpec wants "concrete examples that can be verified" [2]; BMAD wants to prevent silent assumptions [4].
- **When to skip a doc:** Google says that a doc without trade-offs is an "implementation manual", and that one should write the program instead [6].

**Questions to the user while drafting.** Spec Kit asks at most five, one at a time, each with a recommended answer and why it matters [1]. OpenSpec asks only when the answer
affects scope, visible behaviour, compatibility or acceptance criteria, and records smaller assumptions [2].

### What the evidence says

| Content | Evidence |
|---|---|
| Expected behaviour, error details, concrete examples and tests | Measured: more tasks solved in several studies [14, 15, 16] |
| Acceptance scenarios | Measured, in the one study that removed spec sections one at a time: without them the AI needed 7 % more steps. No section changed the success rate, but most of its tasks were too easy to show that [17] |
| An explicit statement of what is authorised | Measured: without it, out-of-scope actions rose from 0–3.9 % to 15.8–21.1 % [18] |
| An incomplete plan | Measured: worse than no plan [19] |
| Separate lists of edge cases, assumptions and entities | No measurable effect in one small study [17] |
| Reasons, risks, decision logs, headers or prose, an ideal length | Opinion only. Vendors disagree: OpenAI asks for self-contained plans that repeat assumptions [21], Anthropic warns that errors in detailed specs spread [20] |

Most studies use small Python tasks, not features with a human approver. The web sources were read through a tool that summarises, so check a quote before using it elsewhere.

## 9. Open questions
- **Two things are read after the approval, and need a new home when their section goes.** Reopening a design reads the parts that no reviewer saw (`unread:`) from Gates. An
  interrupted close looks for the token totals in the spec to know where to go on; the ledger could tell it instead.
- **How long may part 1 be?** Claude proposed about 600 words. Problem, Architecture decision, Plan, Acceptance criteria and Boundaries together take 814 to 1,631 words in CW-3 to CW-9, so that means halving it or more. Settle it in the design, for
  example as a warning and not a refusal.
- **Does it work?** To be seen on the next two or three tickets: the developer approves from part 1 alone, and builders don't stop more often because something is missing.

## 10. Proposed tasks

| ID | Title | Description | Depends on | Suggested tier | Diagrams |
|----|-------|-------------|------------|----------------|----------|
| CW-13 | Seven sections in a spec, four to approve | Replace the list of sections of a spec with Intent, Decision, Acceptance criteria, Scope, Interfaces and details, Chunks and As-built, as in section 4. The developer approves from the first four. Change the definition, the checks, the templates, and the skills and agents that name sections together. Finished specs are marked `structure: legacy`. | CW-9 (done) | medium | workflow, system-map |

## 11. Revision log
- 2027-01-01: first version, from a conversation with the maintainer, three web researchers and one code researcher.

## Sources
Read on 2027-01-01.

1. Spec Kit: [spec template](https://raw.githubusercontent.com/github/spec-kit/main/templates/spec-template.md), [clarify](https://raw.githubusercontent.com/github/spec-kit/main/templates/commands/clarify.md), [reasons](https://raw.githubusercontent.com/github/spec-kit/main/spec-driven.md)
2. OpenSpec: [schema](https://raw.githubusercontent.com/Fission-AI/OpenSpec/main/schemas/spec-driven/schema.yaml), [concepts](https://raw.githubusercontent.com/Fission-AI/OpenSpec/main/docs/concepts.md), [questions](https://raw.githubusercontent.com/Fission-AI/OpenSpec/main/src/core/templates/workflows/propose.ts)
3. Kiro: [feature specs](https://kiro.dev/docs/specs/feature-specs/), [example](https://github.com/kirodotdev/KiroCrew/tree/HEAD/.kiro/specs/config-schema)
4. BMAD: [spec](https://raw.githubusercontent.com/bmad-code-org/BMAD-METHOD/main/skills/method/bmad-agent-dev/references/spec.md), [reasons](https://raw.githubusercontent.com/bmad-code-org/BMAD-METHOD/main/docs/start/why-bmad-works-this-way.md)
5. Agent OS: [shape-spec](https://raw.githubusercontent.com/buildermethods/agent-os/main/commands/agent-os/shape-spec.md)
6. Google: [Design Docs at Google](https://www.industrialempathy.com/posts/design-docs-at-google/)
7. Rust: [RFC template](https://raw.githubusercontent.com/rust-lang/rfcs/master/0000-template.md)
8. Kubernetes: [KEP template](https://raw.githubusercontent.com/kubernetes/enhancements/master/keps/NNNN-kep-template/README.md)
9. Python: [PEP 1](https://raw.githubusercontent.com/python/peps/main/peps/pep-0001.rst)
10. Shape Up: [Write the pitch](https://basecamp.com/shapeup/1.5-chapter-06)
11. MADR: [template](https://raw.githubusercontent.com/adr/madr/main/template/adr-template.md), [outcome first](https://raw.githubusercontent.com/adr/madr/main/docs/decisions/0016-outcome-before-detailed-pros-cons.md)
12. Böckeler: [three spec-driven tools](https://martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html)
13. Eberhardt: [Putting Spec Kit through its paces](https://blog.scottlogic.com/2025/11/26/putting-spec-kit-through-its-paces-radical-idea-or-reinvented-waterfall.html)
14. [Full and underspecified issues](https://arxiv.org/html/2604.14624)
15. [Removing detail from a specification](https://arxiv.org/html/2603.24284)
16. [Tests in the prompt](https://arxiv.org/pdf/2512.21028)
17. [Removing spec sections one at a time](https://arxiv.org/pdf/2608.25399)
18. [Scope of consent](https://arxiv.org/html/2605.18583)
19. [Plans for coding agents](https://arxiv.org/pdf/2604.12147)
20. Anthropic: [Harness design for long-running apps](https://www.anthropic.com/engineering/harness-design-long-running-apps)
21. OpenAI: [ExecPlans](https://developers.openai.com/cookbook/articles/codex_exec_plans.md)
