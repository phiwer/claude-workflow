# Roadmap

Open tasks for the phiwer workflow plugin, added as we progress. Each task is designed with
`/phiwer:wf-design <ID> <title>`. Earlier ideas that are not planned now are in the discovery
snapshot [docs/discovery/software-factory/2026-12-14-discovery.md](docs/discovery/software-factory/2026-12-14-discovery.md),
section 10.

## WF-14 An immutable spec as the contract for the build

**Goal:** define the contract for a spec that is the input to the build phase. Once a spec is
approved nothing edits it, so every result can be traced to the exact spec it came from.

**Decided (2026-12-20):**
- One Markdown file in a strict form, with a proposed template in
  [phiwer/factory/spec-template.md](phiwer/factory/spec-template.md). Every acceptance criterion
  names a check or is marked manual.
- A spec is identified by its ID, version and SHA-256 hash. A correction is a new version file.
- Approval goes in a small file beside the spec, progress in the chunk commits, results in one build
  report per run, the retrospective in a close record.
- `/wf-build` is retired, since it edits the spec throughout.
- A new version does not reuse chunks built under an earlier one.
- The model choice moves from the spec to the factory's config.
- The end user runs `factory check`, `factory approve`, `factory build` and `factory eval`, not
  `python3 <path>`.

**What breaks this today:** the build ticks chunks in the spec and adds As-built notes and the review
line, `/wf-close` adds the retrospective, token totals and status and edits earlier specs, and a new
build overwrites the earlier build report. The build also resumes from the ticks.

**Status:** template proposed from research and from 36 retrospectives of built specs. Next: design
WF-14. Its own spec uses the current format, because nothing can build the new one yet.
