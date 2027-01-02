# A ticket that is on another branch

Read by `/wf-design`, `/wf-build` and `/wf-close` when the script that says where the ticket stands prints `state: elsewhere`:
a branch that is not checked out has a newer copy of the spec. "The script" is the one that the skill started with. Do nothing
else for the ticket before the user has chosen.

1. **Show the lines** as they are, and say what they mean: `branch:` has the newer copy, and `branch state:` is how far the ticket
   is there. `here:` is how far the checked-out copy is, and in which folder. Without that line, no checked-out copy counts.
2. **Ask** (AskUserQuestion), with these options:
   - **"Go to the branch"** (recommended). Say which checkout changes and how, from the command under `next:`: the folder that
     switches to another branch, the worktree that is made, repaired or removed, or the one that gets the newer commits. With a
     `hint: uncommitted changes in` line, say that too. On the yes, run `next:` exactly as it is printed. If it made a worktree,
     enter that one (`EnterWorktree` with its path); if that is refused, ask the user to start the session there, and stop.
     Then run the script again, and go on in the skill with the state that it prints now.
   - **"Go on here"**, only with a `here:` line. Say that the work on the branch is then left out, and may be done twice. On the
     yes, run the script again with `--here`, and go on in the skill with that state. Give `--here` to `ticket.py` and
     `close-check.py` in every later call of this session, `--cleanup` included: without it they lead back to the branch.
   - **"Stop"**: change nothing.

With `next: ask the user` there is no command to run: the worktree of the branch is missing and locked, so it may be on a drive that
is not mounted. Say so, and leave out "Go to the branch"; without a `here:` line, stop.

**When the command fails,** show the error and ask. Never force it, and never stash, delete or unlock anything to make it pass.
`git worktree repair` can end with an error although it worked, so judge it only by what the script prints next.
If that is `elsewhere` again, with another `next:`, ask again; with the same `next:`, show the lines and stop.
