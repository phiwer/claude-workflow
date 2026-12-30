# Trial: one real utopia-game ticket through the factory (WF-32)

Done 2026-12-29 and 2026-12-30 with factory 0.13.0. utopia-game has three Maven modules, a React frontend and Postgres. Its
repo is private, so this page has the numbers and the lessons, and no code. SF-203, a smaller ticket built the same day, is
shown beside the trial ticket, SF-202.

## Result

SF-202 went from design to merge without a hand-back. All 5 chunks passed on the first attempt, no code was changed after
the build, and all 17 acceptance criteria passed.

| | SF-203 | SF-202 |
|---|---|---|
| Chunks, all at the first attempt | 4 | 5 |
| Build time | 49 min | 107 min |
| - builder, its own check runs included | 22.6 min | 63.8 min |
| - checks run by the factory | 25.6 min | 39.6 min |
| - review | 0.9 min | 3.3 min |
| Build cost | 3.56 USD | 12.62 USD |
| Tokens: design, build, close | 7.4M, 2.6M, 1.8M | 16.8M, 19.0M, 1.3M |
| Deviations and spec gaps noted by the builder | 8 and 9 | 20 and 17 |
| Review findings, all nits | 3 | 2, and one difference between spec and code |

The design session of SF-202 was open for 3.9 hours. In 3.4 of them it waited for an answer, 3.2 for one question.

## What went well

- The critic found an old bug before the build that the feature would have made worse. The user put the fix in the same ticket.
- "Stop if" and the notes in the chunks held: the builder never had to stop, and changed no protected file.
- The proof of WF-31 showed that every new check fails without the code.

## What the trial showed

**1. The builder added no type that the spec did not name, but the dependencies were nobody's decision (WF-7).** Every new
top-level type was in the spec. The one nested type was too, without its place. What nobody listed were the dependencies
between packages: 16 new ones, found by comparing the compiled classes with `jdeps`. Package pairs that depend on each
other in both directions went from 11 to 19.

The pairs understate it. Measured later the same day over whole cycles: before the ticket, the largest group of packages in
the game server that all depend on each other, directly or through others, had 14 of its 43 packages. After it, 41 of 44.
On the dependency graph, moving the one shared class to a package of its own brings that to 15.

The builder did not cause that: the spec placed a small shared class in the package that wires everything together, and
eight packages now depend back on it. Goldfish, critic, reviewer, ArchUnit and the person who approved all let it pass,
because no rule covers it and nothing shows it. So a declared list of new types would have caught nothing here. A list of
new package dependencies, shown before the approval, would have.

**2. The design found the architecture rules by itself (WF-54).** Its session was not told about the ArchUnit tests of
SF-203. It read that ticket's spec, named it as deciding where the new code lives, and made a failing architecture test a
reason to stop. No test failed. This is weak evidence against WF-54: the ticket named SF-203 as its predecessor, so the
rules were easy to find.

**3. A rule in prose was broken on purpose, and the checks could not see it (WF-54).** The project says that an action does
not use the database. The new one does, through an interface, so the ArchUnit test passes. The spec named it as an
exception with a reason, and the user approved it. That worked because the session chose to write it down. The section
`Guardrails` of WF-54 would make it a fixed step.

**4. Findings end nowhere (WF-43).** SF-202 left three points and SF-203 three. None was fixed, and none became a ticket by
itself. One matters: a time limit in one process can exceed the time that its caller waits. The review saw it only after
the build; the close record suggests a critic lens for time limits across processes.

**5. The same checks run many times (WF-57).** In SF-202, on top of what is in that ticket:
- 8.7 minutes went to frontend checks, in a ticket without frontend files.
- 4.4 minutes went to the ticket's own checks, whose tests also run in the project's two large suites.
- A chunk with only documents took 4.8 minutes of checks.

**6. The builder's notes are many.** 37 for SF-202. Most settle small things, such as the wording of a message. A few
change behaviour, and they stand between the others without a mark. Nobody has to read them before the merge.

**7. Setting up a project by hand** cost one real problem: a new worktree lacks the installed frontend packages (WF-53).

## Limits

Two tickets in one project, designed by the person who builds the factory. Both ran with Opus. The times are from one
machine that was also used for other work.
