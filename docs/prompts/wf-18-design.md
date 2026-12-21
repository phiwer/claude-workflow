# Brief for /wf-design: WF-18 The way back from a parked build

When `factory build` stops because a chunk failed or the plan was wrong, the skills should help me
choose a way on and take it: fix the code and build again, or correct the plan in a new spec version.
Today I only have the message that the factory prints, and `/wf-design` stops at an approved spec.

## Read first
- `ROADMAP.md`, WF-18.
- `factory/README.md`, from "A correction is a new version" to "When `verify` fails".
- `factory/progress.py` (`read` and `advice`), the end of `cmd_build` in `factory/cli.py`, and `_reports`
  and `_passed_report` in `factory/close.py`.
- `phiwer/skills/wf-design/SKILL.md`, Steps 1, 3 and 8, and `phiwer/skills/wf-close/SKILL.md`, Steps 1
  and 2.
- The retrospective in `docs/specs/wf/wf-16-skills-new-spec.v1.close.md`.

## What the end user should be able to do
1. **See what happened.** After a stopped build, run one skill that reads the build report and the work in
   the tree, and says in a few sentences what failed and whether the code or the plan looks wrong.
2. **Fix the code.** Get to a `factory build --resume` that commits the chunk.
3. **Correct the plan.** Get a version 2 that starts from version 1 and what the build found, goes through
   the design gates that the change touches, and ends with the usual `factory approve` and
   `factory build` commands, for the right branch.
4. **Close the ticket** with `/wf-close` as usual, with a record that shows it took two versions.

## What the code does already
Check these, then build on them instead of designing them again.
- `progress.advice` decides how a new version starts and prints the git commands: stash the unfinished
  work, create the branch `<id>-v2` from the merge base, and bring over the specs, approvals, build reports
  and ledger. If no chunk is committed yet, it only says to write version 2. If version 1 is merged, it
  asks for a new ticket ID.
- An ID given to the factory means its highest version.
- The token ledger is one file per ticket, and `factory close` adds up the build cost over the reports of
  every version. So the roadmap's question about adding up tokens may be answered already.

## Gaps I know of
- `/wf-design` and `/wf-close` take `docPath` from the context file before they look for the highest
  version. With a version 2, a context file that still names version 1 sends them to the wrong spec.
- Step 8 of `/wf-design` gives the build branch as `<id>`, or the worktree's branch. The factory's own
  commands use `<id>-v2`.
- The options printed after a build cover `parked` and `interrupted`, not `failed`, which is what a failed
  `verify` gives.
- In the generated part of the close record, version 1 shows up only in the build cost.

## Settle these with me
- Which skill the person runs after a stopped build: `/wf-design <ID>`, or a new one.
- Who decides between a fix and a new version. My starting point: the skill recommends with reasons, and I
  decide.
- Who runs the git commands from `advice`: the skill after I agree, or me in a terminal. They stash work
  and switch branches.
- Who fixes the code in the `--resume` case: me, or the session. `/wf-design` avoids implementing on
  purpose, to keep diffs and test output out of an expensive context.
- What version 2 carries over from version 1, which gates it goes through again, and how it shows what
  changed.
- Whether version 2 can use the finished chunks of version 1. WF-14 decided that it does not. Reopen that
  only for a concrete problem.
- What the skills do after a failed `verify`, when every chunk is committed.
- What the close record says about the earlier version.

## Constraints
- An approved spec is never edited, and only a person runs `factory approve`.
- Logic about versions, commits and branches belongs in the factory, where it has tests. The skills call
  the command and explain the result. WF-21 will split the two into separate repos, so don't add new links
  between them other than the `factory` command.
- No fallbacks or migration for other projects.
- For every step, say in which git state it runs: which branch or worktree, what is uncommitted, what is
  stashed. Missing that caused most of the review findings in WF-16. Use it as a critic lens too.
- Skills have no tests, so plan a trial run that comes right after the build and not only at the close. A
  scratch repo made from `factory/evals/implement/stops-when-plan-is-wrong` should give a build that
  parks because of the plan.

## Not in this ticket
A builder that proposes changes to the plan itself, running the factory in CI, and moving the factory to
its own repo (WF-21).

I expect tier medium. Start by challenging the problem statement: no build in this repo has parked for
real yet, so tell me what the smallest useful version is.
