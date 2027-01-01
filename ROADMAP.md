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
- [x] **CW-12** (small): an implementer that fixes a review finding goes through the other cases of the same rule before the
  commit (`phiwer/agents/implementer.md`). Such a fix opened a new gap in CW-4 and again in CW-8.
- [x] **CW-13** (medium): seven sections in a spec, four to approve: Intent, Decision, Acceptance criteria and Scope. Interfaces
  and details, and Chunks, are for the builder; As-built comes afterwards. C1, C2 and C3 stay in every spec. Open questions
  and Gates go at the approval, and the token table and `updated` go altogether. Finished specs get `structure: legacy`.
  Needs CW-9. Discovery: `docs/discovery/spec-sections/2027-01-01-discovery.md`. To check on the next two or three tickets:
  the developer approves from the first four sections alone, and builders don't stop more often.
- [x] **CW-14** (small): `/wf-design` always asks to push and open the draft pull request for a medium or large design, right
  after the approved design is committed, instead of offering it once before the approval. Pushing needs a touch of the
  developer's key, so nothing is pushed before they answer, and a push that fails is asked about again. The C4 diagrams are
  always in the description: if `c4-section.py` fails, the cause is fixed first. `/wf-build` asks the same at its start when
  the branch has no open pull request; "Not now" lets the build go on. A pull request before the approval is opened only
  when the developer asks for one.
- [x] **CW-15** (small): make `ticket.py` fast on large repos and fix interrupted-close recovery. Replace full-history
  `git log --name-only` in `ticket_commits()` with `--fixed-strings --grep` plus pathspec-filtered `git log` over both the
  active and archived spec paths, preserving newest-first order so `read_chunks` keeps the latest commit per chunk. In
  `judge()`, treat an archived `built` spec that has uncommitted changes or is not yet at `HEAD` as `built` instead of
  `closed`, fixing the post-archive interrupted-close lockout noted in CW-6 As-built. No prereqs.
- [x] **CW-16** (small): capture all subagent verdicts in the token ledger and simplify worktree temp-context handling in
  `record-token-usage.py` only (skills switch in CW-19/CW-23). Expand `OUTCOME_RE` to record `goldfish`
  (`READY`/`GAPS`/`UNCLEAR`), `outsider` (`CLEAR`/`GAPS`/`UNCLEAR`) and `diagrammer` (`RENDERED`/`NOT_RENDERED`/`FAILED`).
  Add `--cleanup` to delete both main-root and any worktree stray context files for a ticket, and default `--context` to
  `<git-common-dir>/phiwer-workflow/<ticket>-context.json` when omitted (keeping `--context` backward-compatible). No
  prereqs.
- [x] **CW-17** (small): remove build/close friction and wasted Opus calls. In `/wf-build` Step 2.1, handle a failed
  `git fetch origin` like CW-14 handles push (ask to touch the security key and retry, or continue against local
  `origin/main` — failed silently in CW-6, CW-8, CW-9 and CW-13). In `/wf-build` Step 2.5 and `/wf-close` Step 1.4,
  dispatch the test-running subagent with `model: haiku` instead of inheriting the session's Opus (306k Opus tokens on
  `general-purpose` in CW-13). Keep `wf-build/SKILL.md` under its 9,000-byte cap (currently 8,837 bytes — trim redundant
  wording if needed). No prereqs.
- [x] **CW-18** (small): fix small script bugs and drifts across four scripts. `check-spec.py`: run Decision label checks
  against `without_code` so labels in code blocks or inline code do not pass, and hint when an indented `Out of scope`,
  `Stop if` or `Impact` label is treated as missing (CW-13 As-built). `check-rule-citations.py`: drop the hardcoded `ORD`
  default exclusion, avoid scanning default `docs/specs/archive` when `--design-dir` is given (since `--design-dir` already
  globs `archive/` recursively), and add `test_check_rule_citations.py`. `check-rule-coverage.py`: align `INACTIVE_PREFIXES`
  with `list-adrs.py` (`obsolete`, `withdrawn`). `run-agy.py`: retry once on `TimeoutExpired` only (never on sign-in or
  quota errors), splitting `--timeout` across attempts so a stalled request does not burn 9.5 minutes as in CW-9. No
  prereqs.
- [x] **CW-19** (medium): collapse mechanical `/wf-close` checks into one deterministic script (`close-check.py`, or a
  `--close` mode on `ticket.py`) to cut `/wf-close` cost (2.3M–3.1M tokens in CW-8, CW-9 and CW-13, mostly main-session
  cache-read). In one call, report code drift since `{head-sha}`, `git diff --stat` vs. the Chunks table,
  `check-rule-citations.py` and `check-rule-coverage.py`, missing ledger phases, stale merged worktrees, and temp files to
  clean up (with `--cleanup` calling `record-token-usage.py --cleanup` and removing `{TICKET}-*` temp files). Have
  `/wf-build` suggest starting `/wf-close` in a fresh Sonnet session after long builds (>2 chunks or review fixes), staying
  within `wf-build/SKILL.md`'s 9,000-byte cap. Needs CW-15, CW-16, CW-17 and CW-18.
- [x] **CW-21** (small): tie implementer model default to tier, acting on `docs/experiments/implementer-model.md`. Baseline
  Sonnet-medium was 20/20 DONE with 0 STOPPED and 8/8 CLEAN; Opus-medium (CW-3..CW-13) also had 0 STOPPED at 2× the price.
  After confirming with the remaining concurrent Sonnet controls (or on the user's decision), default routine `medium` tickets
  in `/wf-design` Step 7, `implementer.md` and the templates to `sonnet` at `medium` effort, keeping `opus` for `large` or
  subtle `medium` tickets. No prereqs.
- [x] **CW-22** (small): add a strictly opt-in safety net for `small` tickets without adding a spec or `/wf-close`. In
  `/wf-design` Step 2 and `tiers.md`, offer a one-pass `phiwer:code-reviewer` check before commit when a small change
  touches more than two files or a risky path, and allow optional one-line token-ledger recording via
  `record-token-usage.py`. Needs CW-16 (and CW-21 first to avoid `wf-design/SKILL.md` overlap).
- [ ] **CW-23** (medium): slim the design and close skills, and standardize `${CLAUDE_PLUGIN_ROOT}`. The two paths of
  `/wf-design` that most runs skip move into `small-ticket.md` and `reopen.md`, and the implementer brief with its model
  defaults into a shared `dispatch-implementer.md`, which `/wf-build` and `/wf-close` read. `{SKILL_DIR}` goes, the skills
  stop passing `--context` to the token script (using CW-16's default), and `test_plugin.py` caps `/wf-design` at 24,500
  bytes, `/wf-close` at 17,000 and `/wf-build` at 9,000. Smaller than first planned: the 12 KB and 10 KB targets would save
  at most about 2.5% of tokens (estimate), and the design review and the close's gap fixing stay in `SKILL.md`, so CW-7
  still holds. Needs CW-19, CW-21 and CW-22.
- [x] **CW-24** (large): replace the 704-line Bash parser in `commit_gate.py` with a strict allowlist and close the
  partial-commit gaps (revisits CW-4, CW-6 and CW-11). The gate accepts one literal form: `cd <folder>`, `git add` without
  `-f`/`--chmod`, then `git commit` with `-m`, `-F <file>` or `-F - <<'EOF'`, and optional `-- <paths>`. Any other command that
  may commit is refused when the session's folder, or one that it names, has guardrails. On a throwaway copy of the index,
  `git commit --dry-run` shows what the commit leaves out; a file that needs a pass may not be left out or staged in an older
  version. Merges, commits of only free paths, the match of `Workflow:` lines and the question about protected files stay.
  Design approved on 2027-01-01: `docs/specs/archive/cw/cw-24-commit-gate-allowlist.md`. Updates `docs/guide/` too. No prereqs.
- [ ] **CW-25** (medium): replace brittle exact-sentence regexes in `test_plugin.py` (623 lines) with an opt-in behavioral
  smoke harness. Keep structural invariants in `test_plugin.py` (frontmatter, valid paths/agents, banned legacy names,
  word-limit sync, skill byte budgets), prune exact-sentence prose assertions, and promote CW-8's scripted scratch-repo
  dry-run pattern into a separate opt-in/manual smoke harness (outside fast offline `unittest` CI, since live runs cost
  tokens and need credentials) covering `/wf-init`, `/wf-build` and `/wf-close`, closing remaining manual verification debt
  from CW-6 AC14/15 and CW-7 AC8. Needs CW-23.
- [ ] **CW-26** (small): add a launcher script that starts a phase in a fresh session with the right model, so that nobody has
  to remember `claude --model <model>`: for example `<launcher> build CW-19` runs
  `claude --model sonnet "/phiwer:wf-build CW-19"`. A skill cannot do this itself, since a model in its frontmatter holds for
  one turn only. Defaults as in `docs/guide/phases.md`: `opus` for discover and design, `sonnet` for build and close, with a
  way to override. Decide how it gets on the user's `PATH`, since an installed plugin lives in a folder per version. Update
  `README.md` and the guide, which name the `claude --model` lines. Needs CW-19, which changes the same pages and ends a long
  build with the command for a fresh session.
- [ ] **CW-27** (small): make `phiwer:researcher` the actual default in `/wf-design` Step 4 instead of reading code into the
  Opus Elephant context. Zero `phiwer:researcher` subagents were dispatched across CW-8, CW-9, CW-13, CW-19 and CW-24, even
  though `docs/guide/working-effectively.md` says researchers keep code out of the design session—driving 78–84% main-session
  cache-read (5.2M–8.4M Opus tokens) in CW-19 and CW-24. Tighten Step 4 (and Step 5): read directly only for 1–2 small
  already-known files (or the spec itself); dispatch `phiwer:researcher` (Sonnet) in parallel for codebase exploration,
  impact searches across callers/tests/docs, and reading earlier specs or ADRs. Needs CW-23 (avoids `wf-design/SKILL.md`
  overlap and keeps it within CW-23's byte cap).
- [ ] **CW-28** (small): resolve Minor review findings once inside `/wf-build` so they stop spilling into `/wf-close`. In
  five consecutive tickets (CW-8, CW-9, CW-13, CW-19, CW-24), `/wf-build` marked the review `CLEAN` and `/wf-close` then
  dispatched a second `implementer`, `code-reviewer` and test runner to fix Minor findings or small doc polish (472k–862k
  subagent tokens plus ~1M+ main-session tokens each time; in CW-4, CW-8 and CW-19 fixing Minors also introduced new Minors).
  In `/wf-build` Step 2, when Pass 1 has no Blocker or Major but reports Minor findings, ask once right there: "Accept Minors
  as-is (recommended)" or "Fix selected Minors now (1 pass)" before recording `Build review: CLEAN` and handing off to
  close. Needs CW-23 (which frees byte-cap headroom in `wf-build/SKILL.md`, currently 8,989 of 9,000 bytes).
- [x] **CW-29** (small): switch `phiwer/agents/implementer.md` commits from `-F .claude/workflow/<ID>-commit.txt` to
  `git commit -F - <<'EOF'`. CW-24's AC13 manual check showed headless/subagent sessions can be blocked from writing under
  `.claude/`, forcing a fallback to `-m`, and CW-24's commit gate now natively accepts `git commit -F - <<'EOF'`. Update
  `implementer.md`, `guardrails-build.md` if needed, and `test_plugin.py` (keep `commit.txt` in `close-check.py` cleanup for
  in-flight tickets). No prereqs.
- [ ] **CW-30** (small): fix `close-check.py` rule-citation false positives and restore the `run-agy.py` timeout retry
  dropped from CW-18. In `close-check.py`, `never_cited()` passes an empty excluded-prefix set to
  `check-rule-citations.never_cited()`, causing false positives on `(see ARCH-3)` cross-references to `[ARCH-3]` prose rules:
  auto-exclude prefixes defined as `[PREFIX-N]` in the rule files (via `check-rule-coverage.prose_rules()`), restore cwd
  after `os.chdir(ticket.root)` in `never_cited()` and `coverage()`, and fix `ledger()` when `wf-close-s2` exists without
  `wf-close` (CW-19 Accepted gaps). In `run-agy.py`, retry once on `TimeoutExpired` only (never on sign-in or quota errors),
  splitting `--timeout` across attempts so a stalled request does not burn 9.5 minutes as in CW-9. No prereqs.
- [ ] **CW-31** (small): lighter Round-2 rule for `medium` design reviews. Revisits CW-7 for `medium` only: CW-19 (`medium`)
  still ran two full critic + two full goldfish rounds (1.1M subagent tokens plus extra Opus Elephant turns). Keep full-pair
  Round 2 for `large` (and after `UNCLEAR`), but for `medium` allow Round 2 to run only the reader whose concern changed, or
  skip Round 2 when fixes are local clarifications that do not change placement, public interfaces or acceptance criteria.
  Needs CW-23 and CW-27.

## Parallel waves

Tickets in the same wave touch disjoint files and can run in parallel in separate worktrees (only `plugin.json` version
bumps and `ROADMAP.md` ticks merge across PRs):

- **Wave 1 (done):** CW-15, CW-16, CW-17, CW-18, CW-21, CW-24
- **Wave 2 (done):** CW-19, CW-22
- **Wave 3 (ready now; CW-29 done):** CW-23, CW-26, CW-30
- **Wave 4:** CW-27 (after CW-23), CW-28 (after CW-23)
- **Wave 5:** CW-31 (after CW-23, CW-27)
- **Wave 6:** CW-25 (after CW-23; best run after CW-27, CW-28, CW-29 and CW-31 to avoid `test_plugin.py` churn)

CW-2, removing the token ledger, was dropped on 2026-12-31: 5.6.0 repaired the ledger.

CW-20, drawing fewer C4 diagrams, was dropped on 2027-01-01: the diagrammer was 1.6 to 4.6% of a ticket's tokens in the
six token ledgers that record it, and C2 and C3 changed in all nine specs with diagrams that were checked. All three
levels stay.
