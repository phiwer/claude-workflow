# Dispatch an implementer

For `/wf-build` and `/wf-close`. Start a fresh `phiwer:implementer` with exactly this brief:

```
Doc: {doc path}
Chunk: {n, or all}
Guardrails: python3 "{PLUGIN_ROOT}/scripts/run-guardrails.py" --doc {doc path} --chunk {n, or all} --report .claude/workflow/{TICKET}-guardrails.json
Attempts: {maxAttempts, else 3}
Findings: .claude/workflow/{TICKET}-findings.md
```

- `Chunk:` is the chunk's number, or `all` for fixes: review findings or gaps.
- Leave the `Guardrails:` line out when the state or report says `guardrails: inactive`.
- `maxAttempts` is in `git show HEAD:.claude/guardrails.json`.
- Leave the `Findings:` line out for a chunk: it goes only with `all`.
- Write the real path of the plugin in the brief, never `{PLUGIN_ROOT}`.

Set the Agent call's `model` and `effort` from the doc's `implementer` (default `sonnet`, for a large tier `opus`) and
`implementer_effort` (default `medium`), the same for every dispatch.
