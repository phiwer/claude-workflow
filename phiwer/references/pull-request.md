# Pull request

Used by `/wf-close`, and by `/wf-design` after a small change. The user decides: pushing and opening a
pull request are visible to others.

1. **Is there something to open?** Skip this file, and say why in one line, when there is no remote or
   when the work is on the default branch.
2. **Write the text** to `.claude/workflow/{TICKET}-pr.md`, for a reviewer who has not read the spec. At
   most about 200 words; the spec has the rest. Follow the project's pull request template if it has one
   (`.github/pull_request_template.md` or similar). Otherwise:
   - **Why:** the problem and the outcome, in two sentences.
   - **What:** what changed, and where it lives (the placement from the Architecture decision).
   - **How it was checked:** tests, guardrails and review result, and the manual criteria with their results.
   - **Look closely at:** the one or two places where a human eye helps most: deviations from As-built,
     existing tests or protected files that changed, a test that nobody saw fail.
   - **Way back:** from Rollout, if the spec has it.
   - **Spec:** its path. Leave this out when the spec is deleted on close or git ignores it.
   State only what happened. A check that was not run is listed as not run.
3. **Ask** (AskUserQuestion, header "Pull request"). Show the title (`{TICKET} <spec title>`, or by the
   project's rules), the target branch and the text. Options: "Push and open it", "Push and open as
   draft", "Not now".
4. **On yes:** `git push -u origin <branch>`, never with force. Then, on GitHub with `gh` signed in:
   ```bash
   gh pr create --base <default branch> --title "<title>" --body-file ".claude/workflow/{TICKET}-pr.md"
   ```
   with `--draft` for a draft. If the branch has a pull request already (`gh pr view --json url`), pushing was
   enough: give its link. On another host, or without `gh`, use the project's own tool if `CLAUDE.md` names
   one; otherwise push, and give the user the text and the link that the push printed.
5. A refused push or a failed command: show the error and stop here. Never force, never change the remote
   or the sign-in.

Result: `opened <url>`, `pushed` (the user opens it), `not now` or `nothing to open`. Never merge it.
