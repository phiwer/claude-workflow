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
- [x] **CW-23** (medium): slim the design and close skills, and standardize `${CLAUDE_PLUGIN_ROOT}`. The two paths of
  `/wf-design` that most runs skip move into `small-ticket.md` and `reopen.md`, and the implementer brief with its model
  defaults into a shared `dispatch-implementer.md`, which `/wf-build` and `/wf-close` read. `{SKILL_DIR}` goes, the skills
  stop passing `--context` to the token script (using CW-16's default), and `test_plugin.py` caps `/wf-design` at 24,500
  bytes, `/wf-close` at 17,000 and `/wf-build` at 9,000. Smaller than first planned: the 12 KB and 10 KB targets would save
  at most about 2.5% of tokens (estimate), and the design review and the close's gap fixing stay in `SKILL.md`, so CW-7
  still holds. Needs CW-19, CW-21 and CW-22.
  Merged without its manual check (AC8): watch for wrong plugin paths, most of all when a short build goes on to close.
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
- [x] **CW-26** (small): a phase command puts the session on the phase's model until `/clear`: `opus` for discover and design,
  `sonnet` for build and close. A skill cannot do this, since a model in its frontmatter holds for one turn only, so the
  plugin has a mod that names the model on each request. It replaced a planned launcher script, which would have started a
  new `claude` process per phase, while phases are in practice started with `/clear` in the same session.
- [x] **CW-27** (small): make `phiwer:researcher` the actual default in `/wf-design` Step 4 instead of reading code into the
  Opus Elephant context. Zero `phiwer:researcher` subagents were dispatched across CW-8, CW-9, CW-13, CW-19 and CW-24, even
  though `docs/guide/working-effectively.md` says researchers keep code out of the design session—driving 78–84% main-session
  cache-read (5.2M–8.4M Opus tokens) in CW-19 and CW-24. Tighten Step 4 (and Step 5): read directly only for 1–2 small
  already-known files (or the spec itself); dispatch `phiwer:researcher` (Sonnet) in parallel for codebase exploration,
  impact searches across callers/tests/docs, and reading earlier specs or ADRs. Needs CW-23 (avoids `wf-design/SKILL.md`
  overlap and keeps it within CW-23's byte cap). Added 2027-01-01: no researcher ran in any of the ten CW designs from
  CW-3 to CW-24, and eleven design sessions read about 2.7 MB of command output themselves. A sentence in a prompt did
  not hold for CW-12 (the mistake came back in CW-19), so judge this ticket by the counts of CW-39.
- [x] **CW-28** (small): resolve Minor review findings once inside `/wf-build` so they stop spilling into `/wf-close`. In
  five consecutive tickets (CW-8, CW-9, CW-13, CW-19, CW-24), `/wf-build` marked the review `CLEAN` and `/wf-close` then
  dispatched a second `implementer`, `code-reviewer` and test runner to fix Minor findings or small doc polish (472k–862k
  subagent tokens plus ~1M+ main-session tokens each time; in CW-4, CW-8 and CW-19 fixing Minors also introduced new Minors).
  In `/wf-build` Step 2, when Pass 1 has no Blocker or Major but reports Minor findings, ask once right there: "Accept Minors
  as-is (recommended)" or "Fix selected Minors now (1 pass)" before recording `Build review: CLEAN` and handing off to
  close. Needs CW-23 (which frees byte-cap headroom in `wf-build/SKILL.md`, currently 8,989 of 9,000 bytes; 8,720 since
  CW-23). Built to ask also when Pass 1 has a Blocker or Major: CW-9 and CW-19 had two passes and still fixed Minors at
  the close. Minors of Pass 2 are accepted without a question.
- [x] **CW-29** (small): switch `phiwer/agents/implementer.md` commits from `-F .claude/workflow/<ID>-commit.txt` to
  `git commit -F - <<'EOF'`. CW-24's AC13 manual check showed headless/subagent sessions can be blocked from writing under
  `.claude/`, forcing a fallback to `-m`, and CW-24's commit gate now natively accepts `git commit -F - <<'EOF'`. Update
  `implementer.md`, `guardrails-build.md` if needed, and `test_plugin.py` (keep `commit.txt` in `close-check.py` cleanup for
  in-flight tickets). No prereqs.
- [x] **CW-30** (small): fix `close-check.py` rule-citation false positives. `never_cited()` passed an empty excluded-prefix set
  to `check-rule-citations.never_cited()`, causing false positives on `(see ARCH-3)` cross-references to `[ARCH-3]` prose
  rules: prefixes defined as `[PREFIX-N]` in the rule files (via `check-rule-coverage.prose_rules()`) are now excluded, and a
  tag that names a rule and a ticket counts for the ticket. `never_cited()` and `coverage()` restore the current folder, and
  `ledger()` gives the next key when `wf-close-s2` exists without `wf-close` (CW-19 Accepted gaps). The `run-agy.py` timeout
  retry moved to CW-45 on 2027-01-02, since that ticket decides whether `agy` stays. No prereqs.
- [x] **CW-31** (small): lighter Round-2 rule for `medium` design reviews. Revisits CW-7 for `medium` only: CW-19 (`medium`)
  still ran two full critic + two full goldfish rounds (1.1M subagent tokens plus extra Opus Elephant turns). Keep full-pair
  Round 2 for `large` (and after `UNCLEAR`), but for `medium` allow Round 2 to run only the reader whose concern changed, or
  skip Round 2 when fixes are local clarifications that do not change placement, public interfaces or acceptance criteria.
  Needs CW-23 and CW-27. Added 2027-01-01: the second round found new Majors in two of four medium designs (CW-13, CW-19)
  and none in the other two (CW-9, CW-23), so decide by what the first round found and not by the tier alone; the numbers
  are in CW-43. Decided 2027-01-02: in a second round for `medium` the goldfish always comes back, the critic only after a
  Blocker or two Majors. Majors of the critic in round 1 and round 2 of the designs since: CW-33 0 and 0, CW-37 11 in both
  together, CW-38 2 and 0. In the seven medium designs the rule skips four critics, and misses one Major (CW-13).
- [x] **CW-32** (small): the ledger says which plugin ran, and what the critic found. The sessions of CW-19, CW-23 and CW-24
  loaded the plugin from the cache at 7.0.2 or 7.1.0 (`Base directory for this skill` in their transcripts) while `main`
  went from 7.2.0 to 7.6.0, so none of CW-15 to CW-24 has run in a ticket, and no row shows it. The `outcomes` column is
  empty for 14 of 22 `code-reviewer` dispatches because old copies of the script wrote those rows; today's `OUTCOME_RE`
  finds all 22. In `record-token-usage.py`, add a `plugin_version` column to `LEDGER_HEADER`, read from
  `.claude-plugin/plugin.json` next to the script; rows from before stay empty. Give `phiwer/agents/critic.md` one fixed
  last line, `Findings: <n> Blocker, <n> Major, <n> Minor, <n> Nit` (its reports have three spellings and no verdict word,
  so 0 of 15 critic dispatches have an outcome), and record its Blocker and Major counts in `outcomes`. Take the `model`
  of a phase row from the responses of that phase, not from the whole session (`_extract_primary_model`). Done when a new
  row names the version and a critic row its counts. No prereqs.
- [x] **CW-33** (medium): the commit gate takes its free paths from a commit, and a `Workflow:` line always needs its pass.
  Three ways to commit without a pass, each tried in a scratch repo with guardrails. (1) `free_paths()` in
  `run-guardrails.py` reads `specDir` and `roadmapFile` from `.claude/workflow/project-config.json`, which git ignores and
  no run judges: with a changed `src/a.txt` and no pass, `git add -A && git commit -m x` is refused; once
  `{"specDir":"src"}` is written to that file, the same command goes on. `docs/guide/guardrails-reference.md` says that
  the script reads "from commits, never from the working tree". (2) In `judge()` of `commit_gate.py`, a commit that names
  only free paths returns before `check_lines()`, so
  `git add -- ROADMAP.md && git commit -m note -m 'Workflow: CW-1 chunk 2' -- ROADMAP.md` goes on and `ticket.py` counts
  chunk 2 as done. A test pins this, for a chunk that changes only free files. (3) A file under `.claude/workflow/` or
  `.claude/worktrees/` (`DROPPED_PREFIXES`) that the commit takes is never judged, when git does not ignore the folder.
  Decide where the free paths come from: keys in `.claude/guardrails.json` of `HEAD`, which `/wf-init` writes (proposed),
  or the default folder only. Let a `Workflow:` line go on with free paths only when every File cell of that chunk is a
  free path, and refuse a taken file under a dropped prefix. A test for each; update `phiwer/references/guardrails.md` and
  the guide. No prereqs.
- [x] **CW-34** (small): `run-guardrails.py` gives a verdict where it crashes or fails wrongly today. (1) A changed file
  whose name is not UTF-8 makes `write_report()` raise `UnicodeEncodeError`, and one that cannot be read (`chmod 000`) a
  `PermissionError`: a traceback, exit 1 and a cut-off report, where the contract says exit 2 with an `error` report. Such
  a tree can never pass. (2) `grow_only_failures()` takes an append to a test file without a final newline for a removed
  line (`printf 'one\ntwo' > t`, commit, `printf '\nthree\n' >> t` gives `grow-only`, -1 lines), which an implementer
  cannot repair: pass when the old content is the start of the new. (3) A `--report` path that `git status` shows makes
  its own pass invalid, since the state is taken before the report is written: refuse such a path. A test for each. Needs
  CW-33, which changes the same script.
- [x] **CW-35** (small): start the commit gate for every command that can commit, and name the Claude Code version that it
  needs. `hooks.json` starts the gate only for `"if": "Bash(git *)"`. Claude Code's docs call that filter best-effort:
  each part of a compound command is checked and a leading `VAR=value` is dropped, but they say nothing about `env git`,
  `command git`, `/usr/bin/git`, `(git …)`, `time`, `nohup`, `exec` or `xargs`. AC13 of CW-24 showed that
  `/usr/bin/git commit -am` is made without a pass, although `commit_gate.py` refuses it, and the other forms, when it gets
  them (exit 2). As the retrospective of CW-24 asks, try it before the design is settled: a headless run as in AC13
  (`claude -p --plugin-dir phiwer`, with a hook that logs what it gets) for each of those forms. Then decide: no `if` at
  all, with an early exit in the gate before it loads `run-guardrails.py` (one call took 100 to 280 ms on a busy machine),
  or more hook entries with wider patterns. Without `if`, a missing `python3` refuses every Bash command and not only git,
  in every repo (`onFailure: block`): say how that is kept apart. By its docs, `onFailure` needs Claude Code 2.1.295 or
  later, and an older one lets the command go on when the hook fails: check that, and name the lowest version in
  `README.md` and `docs/guide/quick-start.md`. Manual criterion: the same run with the new `hooks.json`. Needs CW-33.
  Outcome: the trial showed that the filter misses only a path to git, and `sh -c`, `bash -c` and `eval`. A second entry,
  `Bash(*/git *)`, starts the gate for the first; the others stay a limit. 2.1.294 lets the command go on, 2.1.295 refuses.
- [x] **CW-36** (small): `close-check.py` reports the ticket's own drift, and its facts on the default branch too.
  (1) `drift()` runs `git diff {head-sha} HEAD`, so a merge of `main` after the review counts: a replay of the close of
  CW-24 lists 17 files, none of them its own, and `/wf-close` Step 1 then asks for a review of them (As-built of CW-24: "No
  reviewer read that merge"). List the files of the first-parent commits that are no merges, and name a merge of the base
  on a line of its own. (2) `changes()` raises "already merged" when `HEAD` is in the base, so a ticket that was built on
  the default branch gets `diff: not checked` and no lines about the Chunks table, and a file outside the plan is never
  named: fall back to the `{base-sha}` of the review line, or to the parent of the ticket's first commit. (3) `run()`
  ignores an option that it does not know (`--clean-up` prints the report, exit 0): refuse it. Needs CW-30, which changes
  the same script.
- [x] **CW-37** (medium): `ticket.py` finds a ticket that is not checked out, or that was merged as one commit.
  (1) `docs_in()` reads only the folders of the worktrees on disk. Without worktrees, which is the default: an approved
  doc on branch `cw-5`, with `main` checked out, gives `state: none` and `next: /wf-design`, which starts a new design;
  with the chunks on a branch whose worktree is gone, `/wf-build` builds them again on `main`. (2) `newest()` wants one
  copy with every commit of the ticket, so after a squash or rebase merge the state is `unclear` ("the copies of the doc
  have diverged") and `close-check.py --cleanup` exits 1; `merged()` and `stale_worktrees()` ask `is_ancestor`, so such a
  worktree never counts as merged or stale. (3) `judge()` says `closed` at the first of the two commits of `/wf-close`
  Step 7, and the skill goes on only with `built`: a close that stops there cannot resume its rule commit, pull request
  and clean-up. (4) `progress_lines()`, and `_table_rows()` of `run-guardrails.py`, take the first `## Chunks`, also inside
  a code block: a fenced sample with a ticked chunk and a `Build review: CLEAN` line makes an unbuilt spec `built`. Read
  the sections as `check-docs.py` does. (5) One worktree with a broken `.git` link makes every ticket `unclear`. (6) A
  ticket without a spec is `state: none` although commits have its ID (11 of 21 finished CW tickets): print
  `commits: <n>`, and let `--cleanup` remove its temp files (five `*-pr.md` of small tickets are left in
  `.claude/workflow/`). Decide how far to look (`git log --all --grep`, `for-each-ref`), and whether a newer copy on a
  branch gives a `hint:` line or changes the state. Needs CW-34 and CW-36. Decided 2027-01-02: look at all local and fetched
  branches; a newer copy there gives the state `elsewhere`, and one that diverged a `hint:` line.
- [x] **CW-38** (medium): the ledger counts the whole phase, and each response once. (1) Each skill records before its last
  steps (`/wf-close` Step 6 before Step 7, `/wf-design` Step 8 item 1, `/wf-build` Step 3 item 1), and what follows is in
  no row: about a quarter of the tokens of the 23 recorded sessions, and most of a close (the `wf-close` row of CW-5 has
  104,599 tokens, and 1.68M follow it). `docs/guide/configuration.md` says "main session plus every subagent", and the
  target of CW-19 for a close cannot be judged. (2) `_record()` reads the live transcript four times while the response
  that called it is still being written: 8 of 33 record calls are off by one response (179,076 tokens of CW-6 and 94,482
  of CW-24 are in both build and close). (3) `_total()` takes `ALL_PHASES_TOTAL` from the context JSON by the name of the
  phase, and that row has `scope=phase`, so a sum over the phase rows counts a closed ticket twice. Decide: record as the
  very last step, or give what no phase owns to the session's next record, or to the clean-up, as a row `<phase>-tail`.
  Read each file once. Compute the total from the CSV, and drop the context JSON with `--context`, `--cleanup` and
  `_merge_stray_contexts`; say what then keeps a response from being counted twice, and who deletes it (26
  `token-session-*.json` and one `discovery-*.context.json` are left in `.claude/workflow/`). Done when the rows of a
  session equal a recount from its transcript. Needs CW-32.
- [x] **CW-39** (small): a report of what ran, against what the plugin says. `test_plugin.py` checks with about 150
  assertions that the prompts say something, not that a session does it (retrospectives of CW-6 and CW-7). The ledger has
  the facts, and read by hand it showed: no `phiwer:researcher` in ten designs, 9 of 10 builds on Opus, the test runner on
  the session's model where the skill says `haiku`, and a second review round in 5 of 5 designs. Add a script, or
  `--mode report` of `record-token-usage.py`, that reads only the CSVs and prints for a ticket: the plugin version, the
  model of each phase, the dispatches by agent and model, the outcomes with the critic's counts, and a `differs:` line for
  each fact that is not what the plugin states (the model in an agent's frontmatter, the phase models, a design without a
  researcher, an empty outcome). Decide whether `/wf-close` shows it before the retrospective. A fact that the CSV lacks
  and `_breakdown()` can count in the same pass may get a column, such as the bytes of command output that the main
  session of a design read (2.7 MB in eleven designs), by which CW-27 can be judged. CW-25 then removes the sentence tests
  that a fact covers. Needs CW-38.
- [x] **CW-40** (small): no two tickets take the same version. A spec names its version when it is designed, and tickets
  are built side by side: 7.2.0 (CW-16, CW-21), 7.4.0 (CW-19, CW-22) and 7.5.0 (CW-19, CW-24) were each taken twice on
  2027-01-01 and set by hand in a merge, and CW-23 was designed as 7.6.0 and released as 7.8.0.
  `.github/workflows/test.yml` runs on `push` only, so a branch that was green stays green when `main` moves: two branches
  that both go from 1.9.0 to 1.10.0 pass, and `main` fails after the second merge. Decide between: (a) no spec names a
  version, it is set at the close, after `main` is merged, one step above the base, and the workflow also runs on
  `pull_request`; or (b) a workflow on `main` raises the version after each merge that changes the plugin, and
  `check-version.py` fails a branch that touches it. Say where the convention stands: a check before a line in
  `AGENTS.md`. `check-version.py` also gives exit 2 for a version with a suffix. No prereqs.
- [x] **CW-41** (small): a small ticket is checked against its own text, and recorded. 11 of 21 finished CW tickets were
  small. Seven changed four files or more, where `tiers.md` says "a couple of files"; ten have no ledger, since CW-22 made
  the record a choice; and CW-18 was ticked although the `run-agy.py` retry that its entry names was not built (now in
  CW-45). In the small path of `/wf-design` (`references/small-ticket.md`): before the commit, list
  each thing that the description or the roadmap entry asks for as done, or as left out with the reason; show the list,
  put it in the commit message, and tick the roadmap only when nothing is left out without the user's yes. Record the
  tokens by default, in one call. In `tiers.md`: a tier in the roadmap is a proposal, and a ticket that names more than
  three things to do, or changes more than four files, tests not counted, is proposed as medium or as two. No prereqs.
- [x] **CW-42** (small): this repo builds with its own guardrails. `HEAD` has had no `.claude/guardrails.json` since 5.0.0
  (`88ff5f6`), so `ticket.py` says `guardrails: inactive` for every ticket: the gate and the runner, 1,441 lines with
  1,799 lines of tests and three tickets (CW-4, CW-6, CW-24), have never judged a build of this repo, and the allowlist of
  7.6.0 has run only in throwaway repos. CW-24 found `/usr/bin/git` only in a live run. (1) Run the test files side by
  side, in a small runner that CI uses too: 392 tests take about four minutes in a row, `test_commit_gate.py` alone 88 to
  146 s, and an implementer runs the checks at every attempt. (2) Write the config as `references/guardrails-setup.md`
  says: the docs check and the tests; `AGENTS.md`, `CLAUDE.md` and `.github/**` protected; decide on `growOnlyPaths` for
  `phiwer/scripts/tests/**` (specs already write `may change existing tests`). The user commits the config outside Claude.
  (3) For the next two tickets, the retrospective counts the refusals by kind, the form of a command or a missing pass:
  in the transcripts of another project, with the older gate, about 16 of 19 were about the form. Needs CW-33, CW-34 and
  CW-40.
  Outcome: `.github/run-tests.py` splits by test, not by file, since one file takes half of the time; all tests take about
  50 to 100 s. `growOnlyPaths` covers all tests. Still to do: the count of (3), in the retrospectives of the next two tickets.
- [x] **CW-43** (medium): a design review that ends when it stops finding things, and leaves nothing important unread. In
  the five designs since the rule of CW-7, the second round always ran, and brought new Majors in three (Majors of the
  critics in round 1 and round 2: CW-9 1 and 0, CW-13 1 and 1, CW-19 2 and 2, CW-23 1 and 0, CW-24 7 and 5 with two
  critics); the goldfish still said `GAPS` in three. A fix brings new findings and there is no third round, so every spec
  since `unread:` exists has it: CW-19, CW-23, and CW-24, a large ticket, with Decision and Scope unread. The readers were
  about a sixth of the recorded cost of ten tickets (an estimate), six retrospectives say that they missed what running
  the code found, and implementers settled 5, 9 and 8 gaps in CW-8, CW-9 and CW-13 without a stop. In `/wf-design` Step 5,
  `critic.md` and `gates.md`: (1) in a second round the critic reports Blocker and Major only (its reports there still
  have 2 to 5 Minors); (2) when the second round has as many Majors as the first, or the goldfish as many guesses, say
  that the doc is not getting better, and offer to split, to accept, or to have named parts read once more; (3) for a
  large ticket, Decision, Scope and the acceptance criteria may not be `unread:` at the approval: one goldfish reads those
  parts. Decide whether (3) is a third round, which CW-7 ruled out. (4) The line of gate 6 keeps the counts of each round,
  and CW-31 is tried on every second medium ticket and judged by the `Gap:` lines and the review findings of the build.
  Needs CW-31 and CW-32.
- [x] **CW-44** (small): one question for the plan of a design. In 22 sessions, 149 of 156 answers were the first,
  recommended option: tier 10 of 10, placement 11 of 11, critic 5 of 5, implementer 9 of 9, branch 5 of 5, approval 11 of
  11. A ticket asks 13 to 20 questions (CW-24: 20). In `/wf-design`, ask for the tier, the branch and the readers (a critic
  or not) in one question, with the proposed plan first and an option to change a part. Name the implementer's model and
  effort in the text of the approval, without a question of its own: "Change something first" covers it. Keep as
  questions of their own: the problem, the placement (gate 7), findings that need a decision, the approval, and the pull
  request, which stays after the approval because a push needs the user's key. Done when a medium design that takes every
  proposal asks five questions besides those about its findings. Needs CW-43, which changes the same steps.
- [x] **CW-45** (small): `run-agy.py` reads a verdict as the agents write it, or `agy` goes. Decide that first: this
  checkout's config sets no role for `agy` today, its reviews of CW-8 and CW-13 confirmed five findings of its own, all
  Minor, and it gave no report in two of its three runs in CW-9. If it goes: `run-agy.py`, `references/agy.md`, its lines
  in the skills, its question in `/wf-init` and its part of the guide, and the retry below is dropped. If it stays:
  `VERDICTS["critic"]` is in lower case and wants "blocker" before "major", so `Findings: 0 Blocker, 2 Major, …` and
  `Blocker: 0, Major: 0, …` count as no report (14 of 31 critic reports in local transcripts). `VERDICTS["code-reviewer"]`
  is found anywhere and `find_verdict()` takes the last match, so `**Verdict:** VIOLATIONS: 2 …` followed by "not CLEAN
  until …" is printed as `CLEAN`, and so is a report that only says "CLEANUP", against `agy.md` ("never counts as a clean
  one"). Read the verdict from its own line, as `OUTCOME_RE` does. The script waits `--timeout` plus 30 s, which with the
  570 of `agy.md` is the longest that a Bash call may take, and a `--doc` that does not exist gives a traceback and exit
  1, where `agy.md` knows 0 and 2. Also retry once on `TimeoutExpired` only
  (never on sign-in or quota errors), splitting `--timeout` across the attempts, so that a stalled request does not burn 9.5
  minutes as in CW-9 (dropped from CW-18, moved here from CW-30). Decided on 2027-01-02: `agy`
  goes, and the fixes and the retry with it. Needs CW-32.
- [x] **CW-46** (small): three fixes in the check scripts, each with a test. (1) `check-rule-citations.py`: `TAG_PATTERN`
  took `(UTF-8)`, `(ISO-8601)` and `(SHA-256)` for ticket tags and reported them as never cited, which the prefixes of
  CW-30 do not cover: a tag counts only when its prefix is a folder of specs. `FRONTMATTER_TICKET` skipped a doc with
  `ticket: CW-6  # note`. (2) `check-rule-coverage.py`: `adr_status()` read fewer forms than `parse()` of `list-adrs.py`
  (`**Status:** Superseded`, `- Status: deprecated`, `### Status`), so it listed a superseded ADR as active; CW-18 aligned
  only the prefixes. Both now use the reader of `list-adrs.py`. (3) `archive-spec.py`, run from a subfolder, archived into
  that subfolder and corrected no link, and it moved a doc from outside `--spec-dir` into the archive: it works from the
  root of the repo, and refuses the second. The fourth fix is CW-48, split off on 2027-01-02. Needs CW-30.
- [x] **CW-47** (small): leftovers in the prompts, and one wording of the gate's limits. `/wf-build` Step 2 names the
  project's `.claude/agents/compliance-reviewer.md`, and `code-reviewer.md` the "Constitution Alignment" sections of
  project agents: both are from the agents that `/wf-init` wrote until CW-8. Remove them, or describe them under "Project
  agents" in `docs/guide/configuration.md`. In `docs/guide/upgrading.md`, the link called "Config" leads to the sections
  of a spec. The gate's limits stand twice, written by hand, in `phiwer/references/guardrails.md` and
  `docs/guide/guardrails-reference.md`, and no test compares them; the review of CW-24 found a limit that was taken out
  although it still held. Add a test that each limit of the reference has its line in the guide, or let the guide link to
  it. Needs CW-28 and CW-35, which change the same files.
- [ ] **CW-48** (small): one reading of the frontmatter, with a test. Split from CW-46. `check-spec.py` takes `<https://…>`
  for a placeholder that was left, and `status: "approved"` or a byte order mark is read by `ticket.py` and refused by
  `check-docs.py`. `archive-spec.py` (`front()`) and `check-rule-citations.py` (`FRONTMATTER_TICKET`) have readers of their
  own too: decide whether they join. CW-37 changes `ticket.py` too, so don't build the two side by side.
- [x] **CW-49** (small): git's background maintenance no longer fails a test. In the CI of CW-45 (run 53291429415),
  `test_ac1_facts_follow_the_lines_of_ticket` of `test_close_check.py` failed once: it compares every file of its scratch
  repo before and after, `.git` included, and `.git/objects/maintenance.lock` was gone in the second snapshot. The same
  commit passed in the push run and in a rerun. `test_commit_gate.py` and `test_ticket.py` compare such snapshots too.
  Turn the background work off in every scratch repo of the tests, such as with `maintenance.auto=false` and `gc.auto=0`
  (not tried yet). Since CW-42 these tests also decide whether a chunk may be committed. Done when a test of the setup
  shows that a commit in a scratch repo starts no maintenance (`GIT_TRACE`). No prereqs.
- [ ] **CW-50** (small): check whether the fixes of CW-27 to CW-47 worked. The analysis of 2027-01-01
  (`docs/discovery/workflow-analysis/`) found that tickets were merged faster than they could be observed in use, and on
  2027-01-02 only CW-38 had all its phases recorded on a version from after it. This is a check of those findings, not a
  second open analysis. Start it when three to five medium tickets have gone from design to close on a plugin that has
  CW-37, CW-39, CW-43 and CW-44, at least one of them in utopia-game, since the analysis used only this repo. Hold other
  changes to the workflow until then. The measures are set before the results are in; "before" is the analysis: (1)
  Design: the median cost of a medium design is at least 20% below 7.16 dollars (CW-8, CW-9, CW-13 and CW-19, at the
  prices of the analysis). (2) Close: each costs less than 1.59 dollars, its tail included (before: 1.59 to 2.31,
  without what came after the record). (3) Research: every design that asks how the code works starts a
  `phiwer:researcher` (before: 0 of 10). (4) Review: no critic reports a Minor in a second round, and the session says
  so when that round has as many Majors as the first (before: 2 to 5 Minors, and a second round in 5 of 5); the builds
  note no more gaps than the 5, 9 and 8 of CW-8, CW-9 and CW-13. (5) Questions: a medium design asks at most five,
  besides those about its findings (before: 6 to 14 in all). (6) Models: every build and close runs on Sonnet, unless
  the user chose otherwise (before: 1 of 10 builds). (7) Small tickets: each has a ledger and its list of done and left
  out in the commit (before: 1 of 11 had a ledger), and none changes more than four files unless the user chose small.
  (8) Gate: fewer than half of its refusals are about the form of a command (before: about 16 of 19), and no commit went
  past it. (9) Ledger: the rows of every session equal a recount from its transcript (before: 25 of 33). (10) Each of
  the 25 bugs of the analysis has a test that holds, or an open ticket. CW-38 changed what the ledger counts, so recount
  the old tickets from their transcripts, where those still exist, before comparing (1) and (2). Compare a ticket of
  utopia-game only with earlier ones there: SF-234, SF-239 and SF-240 took 13.0M to 14.7M tokens for a design, about
  twice as much as here. Done when a new snapshot beside the first says for each measure: met, not met or not enough
  data, with the numbers, and names what the fixes made worse. Only what is not met, or new, becomes a ticket. Needs
  CW-37, CW-39, CW-43 and CW-44.

## Parallel waves

The open tickets by what they wait for. Tickets in the same wave can be built side by side in separate worktrees;
`plugin.json` version bumps, `ROADMAP.md` ticks and `test_plugin.py` may need a merge.

- **Wave 1 (ready now):** CW-31, CW-47, CW-48
- **Wave 2:** CW-25 (best after CW-31, to avoid `test_plugin.py` churn), CW-39,
  CW-43 (after CW-31)
- **Wave 3:** CW-44 (after CW-43)
- **Wave 4:** CW-50 (after CW-37, CW-39, CW-43 and CW-44, and three to five medium tickets built with them)

CW-32 to CW-47 come from an analysis of the plugin, its ledgers and its retrospectives on 2027-01-01, which is kept in
`docs/discovery/workflow-analysis/2027-01-01-discovery.md`.

The ledgers that CW-27, CW-28 and CW-31 cite were written by sessions on plugin 7.1.0 or older. Update the installed
plugin and build two or three tickets before CW-31, so that it is judged on what `main` does.

CW-2, removing the token ledger, was dropped on 2026-12-31: 5.6.0 repaired the ledger.

CW-20, drawing fewer C4 diagrams, was dropped on 2027-01-01: the diagrammer was 1.6 to 4.6% of a ticket's tokens in the
six token ledgers that record it, and C2 and C3 changed in all nine specs with diagrams that were checked. All three
levels stay.
