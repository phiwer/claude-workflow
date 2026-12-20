# Factory

Builds an approved spec from the command line. Python code decides what runs next, whether it
passed, and what is committed. An LLM is called only inside single steps, and it can be any
vendor's. Needs Python 3.10+ and git, nothing else.

```bash
F=<path to the plugin>/factory
python3 $F check WF-4                  # validate the spec, show the steps and workers
python3 $F build WF-4 --branch wf-4    # build it
python3 $F eval all                    # test the single steps (calls the LLM)
```

| Exit code | Meaning |
|---|---|
| 0 | Built. Review findings, if any, are in the build report. |
| 1 | Parked or failed. A person has to decide. |
| 2 | No verdict: invalid input, a broken environment, an unusable answer. |

**A parked chunk** stays uncommitted in the tree. Fix it and add `--resume`: the work is checked
first, and goes to a worker only if it fails. Or discard it and build again. Finished chunks are
never redone, because each chunk's tick is part of its commit.

## The four formats

Every format has a JSON Schema in [`schemas/`](schemas).

### 1. Input: the spec

A Markdown file with frontmatter, as `/wf-design` writes it. It follows the
[Open Knowledge Format](https://github.com/open-knowledge-format/open-knowledge-format), which
asks only for `type` and allows extra fields. Any tool or person can write one. The build needs:

```markdown
---
type: Spec
title: Slugs for article titles
ticket: DEMO-1
status: approved
implementer: opus            # optional: worker for the builder role
implementer_effort: medium   # optional
---
## Implementation
| Chunk | File | Change | Why |
|-------|------|--------|-----|
| 1 | `textkit.py`, `tests/test_textkit.py` | Add `slugify` | … |

### Chunk progress
- [ ] Chunk 1: Add slugify
```

The File cell is a permission: a chunk that changes any other file fails. The runner reads this
into [`build-input`](schemas/build-input.schema.json); `check --json` prints it.

### 2. The build steps

[`defaults/build.json`](defaults/build.json), or the project's own `.factory/build.json`. Each
step has an `id` and exactly one of:

| Key | The step is |
|---|---|
| `uses` | a built-in action: `preflight`, `guardrails`, `commit`, `checks`, `report` |
| `run` | a shell command; exit 0 passes |
| `prompt` | an LLM call: a prompt file, a `role`, `access` (`read` or `write`), a `brief`, and a JSON Schema for the answer (`output`) |
| `forEach: chunk` | a group of steps, repeated per chunk |

To add a linter to every chunk, put `{"id": "lint", "run": "npm run lint"}` after `implement`.

- **`verdict`** says how code derives pass or fail from an LLM's answer: the reviewer lists
  findings, and the runner decides what they mean.
- **`onFail`** is `retry` (default in a group: start the chunk again with the failure report, up
  to `maxAttempts`, then park), `halt` (default elsewhere) or `continue` (record only).
- **Not configurable:** a group ends with `guardrails` and then `commit`, and only a step in a
  group may write. So no workflow can commit unchecked work.

Paths are relative to the workflow file. The checks themselves are in `.claude/guardrails.json`,
see the main README; a build needs that file committed.

### 3. Workers

Built-in defaults, overlaid by `.factory/config.json`. `roles` maps a role to a worker. Order:
`--worker builder=<name>`, then the spec's `implementer`, then `roles`.

```json
{
  "version": 1,
  "roles": {"reviewer": "other"},
  "workers": {
    "other": {"adapter": "command", "command": ["other-cli", "--schema", "{schema_file}", "--out", "{output_file}"]}
  }
}
```

- **`claude`** runs Claude Code headless, without personal settings, hooks, plugins or MCP
  servers, so that it behaves the same for everyone.
- **`command`** runs any program. It gets the prompt on stdin and returns one JSON object that
  fits the schema, in `{output_file}` if the command names it, else on stdout. It edits files in
  the current folder. `other-cli` is a placeholder; no second vendor has been tried yet.

A builder has a shell and is **not sandboxed**. The guardrails judge what it leaves in the repo,
not what it does elsewhere. Run builds in a container when that matters.

### 4. Output

- **Build report:** `docs/builds/<ticket>-build.md`, `type: Build Report`, with the result,
  attempts, findings and cost.
- **Records:** `.factory/runs/<ticket>/<run>/steps/<n>-<step>/` holds `input.json`, the prompt,
  the raw answer and `result.json` of every step, all in [one shape](schemas/step-result.schema.json).
  Git ignores the folder.

## Evals

Every step is (repo + input) → (verdict + output), so every step can be tested alone. A case is
a folder `evals/<step>/<name>/`:

```
case.json    step, input, graders
repo/        the repo the step starts from
change/      optional: files laid over it, committed or not
hidden/      optional: tests the worker never sees, used for grading
```

Graders are code, never an LLM: `verdict`, `output` (a value or list item in the answer),
`guardrails`, and `command`.

```bash
python3 $F eval review --trials 5                              # one step
python3 $F eval review --trials 5 --worker reviewer=sonnet \
    --baseline .factory/runs/evals/<earlier>/results.json       # compare with an earlier run
```

To improve a step: turn a build that went wrong into a case, run the cases for a baseline, change
the prompt or the worker, and compare. The prompts are [`agents/implementer.md`](../agents/implementer.md)
and [`agents/code-reviewer.md`](../agents/code-reviewer.md), shared with `/wf-build`.

## Code

`engine.py` is the loop, with the whole policy in `decide()`. `steps.py` runs one step,
`workers.py` is the only file that knows a vendor, `spec.py` reads the input, `workflow.py` the
steps and config, `report.py` writes the output, `evals.py` the evals.

```bash
python3 -m unittest discover -s phiwer/factory/tests    # no LLM calls
```
