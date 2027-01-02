# A small ticket

Read when the user confirms the small tier. Steps and quoted headings are those of `/wf-design`.

For **small**: no doc. Run Step 2b first if `jira.enabled`. Create the plan's branch, if it has one. State the files you intend to touch
and why, then implement directly in this session, following CLAUDE.md and `.claude/rules/`, with tests: write the test of
new or fixed behaviour first and see it fail. Escalate to medium if the change turns out bigger than it
looked. Then finish it here, and use none of this skill's other steps:

1. **Compare it with the ticket.** Before you change anything, list each thing that the user's description, the
   ticket's entry in `roadmapFile` and, if active, its Jira ticket ask for, one line each, in their words; a decision that they leave
   open is one too. After the change, compare each line with the diff, not with what you remember, and mark it `done` or
   `left out: <reason>`. Show the list. Do what is missing, or ask the user whether it may be left out. As long as
   something is left out without the user's yes, the roadmap entry is not marked complete. When a later item changes
   what was done, correct the list and show it again.
2. **Check it.** If `git cat-file -e HEAD:.claude/guardrails.json` succeeds, guardrails apply. Before you
   change anything, note `git rev-parse HEAD` as the base and ask the user about files that are changed
   already. If the `roadmapFile` has an entry for the ticket and is not under `freePaths`, mark it complete before the run,
   if item 1 allows it, because it needs the pass too. `freePaths` is in `git show HEAD:.claude/guardrails.json`, and is `docs/specs/**` without the key; a file
   that the config protects counts as not under it. After the change, from the repo root:
   ```bash
   python3 "{PLUGIN_ROOT}/scripts/run-guardrails.py" --change --base {base} --report ".claude/workflow/{TICKET}-guardrails.json"
   ```
   Set the Bash timeout above the sum of the checks' `timeoutSec` (default 600 each), or run it in the
   background. Fix what fails, three runs at most, then ask the user. A protected file or an existing test
   that has to change is the user's decision: ask, and add `--allow <path>` for each one they accept. Without
   guardrails, run the test and static-analysis commands in CLAUDE.md.
3. **Offer a review** when the change touches more than two files, tests not counted, or a risky path: security, privacy,
   money, stored data or concurrency. Otherwise don't ask; the user can still ask for one. Ask (AskUserQuestion),
   with the reason: "No review" or "Review". On a yes, dispatch one fresh
   `phiwer:code-reviewer`, with only:
   ```
   Goal: <what the change must do, in one or two sentences>
   Change: uncommitted, against {base, else HEAD}
   Files: <every changed, new or deleted file>
   ```
   Check its findings against the code. Fix each Blocker and Major that holds, then do item 2 again, with three new runs at most. There is no second
   review: tell the user what was fixed, and what you left and why. A fix that needs a design decision makes the ticket medium.
4. **Commit** after a pass, by the project's commit rules. Put the list of item 1 as it now stands in the commit message, below
   the subject. With guardrails, a hook refuses the commit unless the
   files are exactly the ones that passed in item 2: after any later change, run it again. Give the commit a command
   of its own (only `git add` may come before it), with a plain `-m` or `-F <file>`. If a protected file or an
   existing test changed, the hook asks the user at the commit; if they say no, commit nothing and ask how to go on.
   If `roadmapFile` is set and the file has an entry for the ticket, mark it complete in the same commit, if item 1 allows it
   and item 2 did not do it. On the
   default branch, unless the user chose it in the plan, ask first whether to create a branch.
   **Tokens,** unless the user said not to: run this just before the commit, in one Bash call, and put
   `{specDir}/token-ledger/{TICKET}.csv` in it, and every other ledger that the record printed. With guardrails, when the
   ledger is not under `freePaths`, run the command of item 2 once more after recording; otherwise that file needs no new run. If it fails or
   writes no file, go on without it. Record once: when the commit is refused and tried again, keep the rows that are there.
   ```bash
   python3 "{PLUGIN_ROOT}/scripts/record-token-usage.py" --phase small --ticket "{TICKET}" --ledger-dir "{specDir}/token-ledger"
   ```
5. **Pull request:** follow `{PLUGIN_ROOT}/references/pull-request.md`. "Why" and "What" come from this
   conversation.
6. **Jira**, if active: post the closing comment (`Closing comment` in `jira.md`). Then move the ticket to
   `statuses.inReview`, unless the user chose "Not now" for the pull request. No `/wf-close` runs for small tickets.
7. **Clean up:** after the commit and the pull request, delete the ticket's temp files:
   ```bash
   python3 "{PLUGIN_ROOT}/scripts/close-check.py" {TICKET} --cleanup
   ```
   Add `--pr-open` when the pull request is open; without it the script keeps `{TICKET}-pr.md`. Show the user the `kept:`,
   `unknown:` and `could not delete:` lines. When it prints only the state of the ticket, it deleted nothing, such as when no
   commit has the ticket's ID in its subject: say so, and go on.
8. **Finish:** say what was done and what was left out, and name each Jira update that was left out, if any.
