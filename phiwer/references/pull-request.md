# Pull request

Used by `/wf-close`, and by `/wf-design` after a small change. `/wf-design` also uses it for a medium or large
design, and `/wf-build` at its start, with the differences under "For a design". The user decides: pushing and opening a pull request are
visible to others.

1. **Is there something to open?** Skip this file, and say why in one line, when there is no remote or
   when the work is on the default branch.
2. **Write the text** to `.claude/workflow/{TICKET}-pr.md`, for a reviewer who has not read the spec. At
   most about 200 words; the spec has the rest. Follow the project's pull request template if it has one
   (`.github/pull_request_template.md` or similar). Otherwise:
   - **Why:** the problem and the outcome, in two sentences.
   - **What:** what changed, and where it lives (Placement in Decision).
   - **How it was checked:** tests, guardrails and review result, and the manual criteria with their results.
   - **Look closely at:** the one or two places where a human eye helps most: deviations from As-built,
     existing tests or protected files that changed, a test that nobody saw fail.
   - **Way back:** from `### Rollout`, if the spec has it.
   - **Spec:** its path. A small ticket has none.
   State only what happened. A check that was not run is listed as not run.
3. **Ask** (AskUserQuestion, header "Pull request"). Show the title (`{TICKET} <spec title>`, or by the
   project's rules), the target branch and the text. Options: "Push and open it", "Push and open as
   draft", "Not now".
4. **On yes:** `git push -u origin <branch>`, never with force. Then, on GitHub with `gh` signed in:
   ```bash
   gh pr create --base <default branch> --title "<title>" --body-file ".claude/workflow/{TICKET}-pr.md"
   ```
   with `--draft` for a draft. If the branch has an open pull request already, see "The branch has one already". On
   another host, or without `gh`, use the project's own tool if `CLAUDE.md` names
   one; otherwise push, and give the user the text and the link that the push printed.
5. A refused push or a failed command: show the error and stop here. Never force, never change the remote
   or the sign-in.

Result: `opened <url>`, `updated <url>`, `pushed` (the user opens it), `not now` or `nothing to open`. Never merge it.

## For a design

The pull request shows a medium or large design, and its code follows on the same branch. `/wf-design` always asks for it
once the approved design is committed, and `/wf-build` asks at its start when the branch has no open one. Before the
approval there is one only when the user asks for it. Follow the items above, but:

- **Text:** only "Why", "What" (what will change, and where it will live), "Look closely at" (the decisions that
  need a second opinion) and "Spec". Start with the line "Design only: the code follows on this branch." Then add the
  diagrams.
- **Diagrams:** always there. Copy them with the script, never by hand. They don't count towards the 200 words.
  ```bash
  python3 "{SKILL_DIR}/../../scripts/c4-section.py" "{doc path}" >> ".claude/workflow/{TICKET}-pr.md"
  ```
  If it fails, fix the cause first: a wrong path, or diagrams that the spec lacks. Have those drawn as in
  `{SKILL_DIR}/../../skills/wf-design/references/c4.md`, and commit the spec. Then run the script again.
- **Always a draft,** so that nobody merges a design without its code. The options are "Push and open as draft" and
  "Not now".
- **Ask before every push,** also one to a pull request that is open already. A push can need a touch of the user's
  security key, and they may be away: push only right after their yes.
- **A push that fails,** or a `gh` command: instead of item 5, show the error and ask again, with "Try again" and
  "Not now", as often as it takes. Never force, and never change the remote or the sign-in.

## The branch has one already

`gh pr view --json url,state,isDraft,body` shows it. One whose `state` is not `OPEN` does not count: open a new one.

- **For a design:** if the diagrams or the text have changed, write the text again. Ask, with "Push and update" and
  "Not now". On yes: `git push`, and for a new text `gh pr edit --body-file ".claude/workflow/{TICKET}-pr.md"`.
- **When the work is done** (`/wf-close`, or a small change): the description may still be the one from the design.
  Write the text of item 2. If the present description has the heading "C4 diagrams", add the diagrams again with the
  script above, from the spec where it is now. Keep what a person has added to the description. In item 3 say that
  the description is replaced, and offer "Push, update and mark ready", "Push and update" and "Not now"; leave out
  the first when it is not a draft. On yes: `git push`, `gh pr edit --title "<title>" --body-file
  ".claude/workflow/{TICKET}-pr.md"`, and for the first option `gh pr ready`.
