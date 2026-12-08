# DocStale Architecture

DocStale is a stateless, single-process pipeline running inside one GitHub Actions job. No server, no database, and no external storage.

```
Pull Request event (opened, synchronize, reopened)
  │
  ▼
[1] diff_reader      git diff base..head ──▶ list[ChangedFile]
  │
  ▼
[2] change_detector  AST compare ─────────▶ list[SymbolChange]   (Filter 1)
  │  (empty -> write summary, exit 0)
  ▼
[3] doc_parser       Markdown ────────────▶ list[DocSection]
  │
  ▼
[4] matcher          SymbolChange × DocSection ──▶ list[Suspect] (Filter 2)
  │  (empty -> write summary, exit 0)
  ▼
[5] verifier         1 LLM call per suspect ──▶ list[Verdict]    (Filter 3)
  │
  ▼
[6] reporter         Verdicts ────────────▶ PR comment, Job Summary, JSON
  │
  ▼
[7] github_client    PyGithub API calls (upsert comment, diff suggestions)
```

## Design Principles
- **Pipeline of pure functions:** Only `diff_reader` (git), `verifier`/`llm` (Google Gemini API), and `github_client` (GitHub API) perform external I/O.
- **Cheap before expensive:** Deterministic AST and name-matching filters run before any LLM call.
- **Single LLM call per suspect section:** Multiple symbol changes affecting the same section are batched into one prompt.
- **Idempotent:** Re-running on the same PR updates the single `<!-- docstale -->` comment in place.
- **Protocol boundaries:** `LLMClient` and `GitHubClient` are small protocols so unit tests run with zero network access.
