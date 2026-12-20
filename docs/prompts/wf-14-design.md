# Brief for /wf-design: WF-14 Immutable spec as the contract for the build

Make the approved spec an immutable, versioned contract between design and build, and make the
factory usable as a plain `factory` command.

## Read first
- `ROADMAP.md`, WF-14: what is already decided. Don't reopen those decisions unless you find a
  concrete problem with one.
- `phiwer/factory/spec-template.md`: the proposed format.
- `phiwer/factory/README.md` and the code in `phiwer/factory/`.
- `docs/specs/wf/wf-4-headless-build-runner.md`: how the factory was built, and its open questions.

## What the end user should be able to do
1. Run `/wf-design`, which produces `<id>-<name>.v1.md` in the new format.
2. Run `factory approve WF-20`. It validates the spec, shows the chunks, files and checks it
   understood, asks me to confirm, and saves the approval with the spec's SHA-256 hash in a file
   beside it.
3. Run `factory build WF-20`. It refuses a spec that isn't approved or has changed, and never edits
   it. Progress goes in the chunk commits, results in one build report per run.
4. Run `factory check` and `factory eval` the same way. Nobody should need to type `python3 <path>`.

## Settle these with me
- How the `factory` command is installed and updated on Linux, macOS and Windows, and how it stays in
  step with the plugin version.
- The exact grammar of each section a script reads, and the error for a line it doesn't understand.
- What the Impact search covers, and how it stays useful for common names.
- How a build resumes from commits, also after a rebase or squash.
- What `/wf-close` reads and writes when it can no longer edit the spec.
- What happens to `/wf-build`, and to specs in the old format.

## Constraints
- Python standard library only, and no vendor-specific fields in the spec.
- Write this ticket's own spec in the current default format, because nothing can build the new one
  yet. Include one complete spec in the new format as a test fixture.
- The factory will probably build this ticket itself. Plan for it changing its own files during the
  build, and for this repo having no `.claude/guardrails.json` yet.
- If this is too big for one ticket, propose a split before going into detail.

I expect tier large. Start by challenging the problem statement and the template.
