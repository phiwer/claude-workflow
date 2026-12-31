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
- [ ] **CW-9** (medium): one structure for all specs and ADRs, the sections that `/wf-close` adds included. `check-docs.py`
  checks every spec and ADR against it. Has no draft spec yet.
- [x] **CW-10** (small): a pull request opened during the design shows the C4 diagrams in its description.
- [ ] **CW-11** (small): a test goes through the options of `git commit -h` and fails for one that the commit gate does not
  know. Ways around the gate were found only by running it, in CW-4 and again in CW-6. Has no draft spec yet.
- [ ] **CW-12** (small): an implementer that fixes a review finding goes through the other cases of the same rule before the
  commit (`phiwer/agents/implementer.md`). Such a fix opened a new gap in CW-4 and again in CW-8. Has no draft spec yet.
- [ ] **CW-13** (medium): fewer sections in a spec. Needs CW-9. A comparison with ten other frameworks on 2026-12-31 suggests: C4
  only for the levels that change, Rollout by risk and not by tier, one line for the main risk, no token table, and no Open
  questions or Gates after the approval. Open: whether Architecture decision and Plan become one. The Retrospective stays,
  because `/wf-close` searches it. Has no draft spec yet.

CW-2, removing the token ledger, was dropped on 2026-12-31: 5.6.0 repaired the ledger.
