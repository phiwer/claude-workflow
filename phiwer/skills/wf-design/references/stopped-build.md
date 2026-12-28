# After a stopped build

Read this only when Step 1 of the skill sends you here. `factory status {TICKET}` has said where the
ticket stands; facts about versions, commits and branches come from there, never from your own reading of
git. Your part is to explain them, to recommend a way on, and to write the new version if the plan is
wrong. There are three ways on: run it again, fix the code, correct the plan.

Everything here is for `ROOT`, the ticket's home (Step 0 of the skill), also the git commands that `status`
prints. When `status` was run in another folder, its ways on start with `The files are in <path>.`, that path is
`ROOT`, and each git command has `-C <path>`: run it as it is printed, from any folder. Run in `ROOT`, `status`
prints them without `-C`.

Start at the section that fits what `status` printed:
- the ways on: section 1
- the commits do not fit this version: show the message. If it says how to go on with a new version, ask the
  user whether to do that, and go to section 4. If not, stop: the user has to put the commits right first
- the branch is for a version that is not written yet: the git commands have been run already, so go to
  section 4, step 3. The commits that `status` lists are the ones that stayed behind

## 1. See what happened

Read the build report that `status` names after `Last build:`, and the open chunk in the spec (the first one
that is not finished). Without a report the build was killed: say so. Open changed files only if the report
leaves the cause open. Say in a few sentences what failed, and recommend a way on with the reason:

| Sign | Points to |
|---|---|
| cost limit, worker error or timeout, a missing tool, a check that has nothing to do with the chunk | run again |
| a check fails because of code in files that the chunk lists; a listed file is missing | the code |
| the fix needs a file that the chunk does not list; a removed name is left in such a file | the plan |
| the builder stopped because an assumption, a criterion, a check or a decision is wrong | the plan |
| "something was committed during the chunk" | run again, after `git revert --no-edit <commit>` for each commit that the builder made, newest first |

`status` does not know the last case, and its commands fail without the revert. Find the builder's commits
with `git log`, and put the reverts before the command that you give the user.

These signs are a help, not a rule. If the report says something else, go by the report.

## 2. Ask

Show the commands from `status`, then ask with AskUserQuestion which way to go, the recommended one first. The
option for the plan says that choosing it runs the shown git commands. Do nothing before the answer.

## 3. Run again, or fix the code

Print the command from `status`, and end. If `status` starts with `First commit or restore:`, print those files
too, because the build refuses them. For a fix, also print the files that the chunk may change, as `status` lists
them; the user makes the fix, or a builder does when the build runs again, since it checks the uncommitted work
first.

Do not build, do not fix the code, and **write nothing**: no token rows, no context file, no spec change, no
commit. The build works out from the tree that it goes on with the open chunk, so the tree has to stay as it is. Steps 2 to 8 of the skill do not run.

## 4. Correct the plan

The tier is the one in the context file. Without a context file, ask the user for it.

1. **Settle what is in the way.** If `status` names files to commit or restore first, settle that with the user
   and run `factory status {TICKET}` again.
2. **Run the shown git commands** of the third way unchanged, in one call: in `ROOT`, or as they are when they
   have `-C <path>`. If one fails, show the message and stop.
   - No commands, only `write version <n>`: stay on the branch.
   - It asks for a new ticket ID: say so, and stop.
   - It names a worktree that has the branch, or a branch to rename first: say so, and stop.
   - It ends with `run factory status {TICKET} there`: the branch existed already. Run that, and go by Step 1 of
     the skill again.
3. **Commits that stay behind.** If any are listed, ask which ones the new version needs. Cherry-pick those that
   are not there yet, oldest first; for a merge, merge the same branch again with `git merge`. If git reports a
   conflict, abort it (`git cherry-pick --abort`, `git merge --abort`), show it and ask.
4. **Write the new version.** `<n>` is the version that exists, usually the one whose build stopped.
   - Copy the spec to the next version's file name (`….v1.md` → `….v2.md`) and set `version` in the frontmatter.
     If that file is there already, go on with it. Never edit the earlier version.
   - Put `Changed from version <n>: <what and why>` under the title, with the path of the build report if there
     is one.
   - The copy has to stand alone, because a builder reads nothing else. Keep the IDs of what stays.
   - Add to the Decisions log what the build found, the commits that stayed behind and the stash
     (`{TICKET} v<n>, unfinished`), as far as there are any. Keep the earlier lines.
   - Set `docPath` in the context file `{ROOT}/.claude/workflow/{TICKET}-context.json`. If there is no context
     file, create it as in Step 3 of the skill.
   - The tier stays, unless the user wants another.
5. **Go through the gates that the change touches.** Untick all of them.
   - Gates 1 to 4 are ticked again when the user confirms that they still hold. What the build disproved is redone:
     the wrong assumption is replaced, and the choice that failed goes to Decisions and Alternatives.
   - Gates 5 and 6 are always redone, with a new goldfish.
   - The chunks all stay, also those that were built before, since the new version starts without them.
6. **Go on with Steps 5 to 8 of the skill.** The stash stays; `factory close` names it at the end.
