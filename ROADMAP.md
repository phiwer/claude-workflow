# Roadmap

Open tickets for claude-workflow, in the order to build them. The goal is a lean workflow; the rigorous one is the
software factory, which has its own repo. Start a ticket with `/phiwer:wf-design <ID>`.

A draft spec exists for each ticket. For medium and large tickets it is added to `docs/specs/cw/` on the ticket's branch
when the ticket starts; a small ticket has no spec in the repo.

- [x] **CW-1** (small): leave the model to the session. `model:` in a skill holds for one turn only.
- [x] **CW-3** (medium): reduce Jira to status changes and one closing comment, with optional offers to create or improve
  a ticket.
- [x] **CW-4** (large): a hook refuses a commit that has not passed the guardrails.
- [x] **CW-5** (medium): one script says where a ticket stands.
- [x] **CW-6** (large): implementers check and commit their own chunk. Needs CW-3, CW-4 and CW-5. Tried on two or three real
  tickets, one with five chunks or more, before 6.0.0 is released: still to do (AC14 and AC15 in its spec).
- [x] **CW-7** (medium): one review round in the design, a second only over changes. Needs CW-6. Checked during the next
  medium or large design: still to do (AC8 in its spec).
- [x] **CW-8** (medium): reduce `/wf-init` to what the workflow needs. Needs CW-6.
- [x] **CW-9** (medium): one structure for all specs and ADRs, the sections that `/wf-close` adds included. `check-docs.py`
  checks every spec and ADR against it.
- [x] **CW-10** (small): a pull request opened during the design shows the C4 diagrams in its description.
- [x] **CW-11** (small): a test goes through the options of `git commit --help-all` and fails for one that the commit gate does
  not know. Ways around the gate were found only by running it, in CW-4 and again in CW-6.
- [ ] **CW-12** (small): an implementer that fixes a review finding goes through the other cases of the same rule before the
  commit (`phiwer/agents/implementer.md`). Such a fix opened a new gap in CW-4 and again in CW-8. Has no draft spec yet.
- [x] **CW-13** (medium): seven sections in a spec, four to approve: Intent, Decision, Acceptance criteria and Scope. Interfaces
  and details, and Chunks, are for the builder; As-built comes afterwards. C1, C2 and C3 stay in every spec. Open questions
  and Gates go at the approval, and the token table and `updated` go altogether. Finished specs get `structure: legacy`.
  Needs CW-9. Discovery: `docs/discovery/spec-sections/2027-01-01-discovery.md`. To check on the next two or three tickets:
  the developer approves from the first four sections alone, and builders don't stop more often.
- [ ] **CW-14** (small): `/wf-design` always asks to push and open the draft pull request for a medium or large design, right
  after the approved design is committed, instead of offering it once before the approval. Pushing needs a touch of the
  developer's key, so nothing is pushed before they answer, and a push that fails is asked about again. The C4 diagrams are
  always in the description: if `c4-section.py` fails, the cause is fixed first. `/wf-build` asks the same at its start when
  the branch has no open pull request; "Not now" lets the build go on. A pull request before the approval is opened only
  when the developer asks for one. Has no draft spec yet.

CW-2, removing the token ledger, was dropped on 2026-12-31: 5.6.0 repaired the ledger.
