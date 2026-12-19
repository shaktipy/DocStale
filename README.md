# DocStale

**Catch stale docs before they merge.**

## Problem & Origin

Every time code changes in a pull request, documentation silently drifts out of sync—and reviewers rarely catch it because the docs aren't in the diff. DocStale was built from firsthand frustration with updating docs manually after code changes, bringing automated staleness checks directly into the GitHub PR workflow alongside code review.

## See It in Action

Walkthrough from a real PR ([PR #2](https://github.com/shaktipy/DocStale/pull/2)):

1. **Stale section detected + inline GitHub suggestion** (ready for 1-click commit when the doc is in the PR diff):

   ![Stale doc detected with inline suggestion](docs/images/01-stale-detected-suggestion.png)

2. **PR comment with exact reason and diff fix** (flagging the stale section and why it drifted):

   ![PR comment showing stale doc details](docs/images/02-pr-comment-diff-details.png)

3. **Suggested fix diff block** (continuation of the minimal, style-preserving diff in the PR comment):

   ![PR comment diff fix block](docs/images/03-pr-comment-diff-continued.png)

4. **Automatic clean-state update** (after applying the fix, DocStale edits the existing comment to `no stale docs as of <sha>` instead of posting a duplicate):

   ![Clean state PR comment updated in place](docs/images/04-clean-state-comment-updated.png)

## Quick Start

Add `.github/workflows/docstale.yml` to your repository:

```yaml
name: DocStale
on:
  pull_request:
    types: [opened, synchronize, reopened]
    paths: ["**.py"]

permissions:
  contents: read
  pull-requests: write

jobs:
  docstale:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: { fetch-depth: 0 }
      - uses: shaktipy/DocStale@v1
        with:
          groq_api_key: ${{ secrets.GROQ_API_KEY }}
```

### Required Permissions & Secrets
- `contents: read` — read repository files and git history (`fetch-depth: 0` is required so base and head SHAs are available).
- `pull-requests: write` — post or update the DocStale PR comment and inline review suggestions.
- `GROQ_API_KEY` — add your Groq API key in **Settings → Secrets and variables → Actions**. Works on Groq's free tier (no credit card required), and deterministic filters in Stages 1–4 ensure the LLM is only called for matching suspect sections. On fork PRs or runs where the secret is unavailable, DocStale exits `0` with a Job Summary notice without failing CI.

### Inputs & Outputs

| Input | Default | Description |
| --- | --- | --- |
| `groq_api_key` | `""` | Groq API key (passed from repo secret) |
| `github_token` | `${{ github.token }}` | GitHub token for PR comments |
| `docs_path` | `README.md,docs/` | Comma-separated Markdown files or folders |
| `model` | `openai/gpt-oss-120b` | Groq model name |
| `comment_when_clean` | `false` | Post a PR comment even when nothing is stale |
| `max_sections` | `10` | Max LLM calls per run |
| `fail_on_stale` | `false` | Fail the workflow step if stale docs are found |

| Output | Description |
| --- | --- |
| `stale_count` | Number of stale documentation sections found |
| `checked_count` | Number of suspect sections checked |
| `report_path` | Path to `docstale-report.json` |

## How It Works

```
Pull Request (.py changed)
  │
  ▼
[1] diff_reader      git diff base..head -> changed .py files
  ▼
[2] change_detector  AST compare (added/removed/signature/default/decorator/docstring)
  ▼
[3] doc_parser       Markdown -> heading-based sections + code refs
  ▼
[4] matcher          Deterministic symbol/parameter name matching -> suspects
  ▼
[5] verifier         1 structured Groq call per suspect section (max_sections cap)
  ▼
[6] reporter         PR comment (<!-- docstale -->), Job Summary, docstale-report.json
```

## When Does DocStale Stay Quiet?
DocStale is designed for low false-positive noise:
- **Test/comment/whitespace-only changes:** Filtered deterministically in Stages 1–2; zero LLM calls, no PR comment.
- **Pure body-logic refactors:** Ignored in v1 AST comparison; zero LLM calls, no PR comment.
- **No matching doc sections:** Skips the LLM entirely; no PR comment.
- **Verified accurate:** If the LLM confirms the docs are still accurate, no new PR comment is created (unless `comment_when_clean: true`). If a prior DocStale comment exists on the PR, it is updated in place to `DocStale: no stale docs as of <sha>`.

## Where to Find History
1. **PR Comment:** Single idempotent comment (`<!-- docstale -->`) updated on each push.
2. **Job Summary:** Markdown table written on every run to `$GITHUB_STEP_SUMMARY`.
3. **JSON Artifact:** `docstale-report.json` uploaded via `actions/upload-artifact` on every run.

## Sanity Evaluation Suite

The `tests/fixtures/` sanity suite covers 8 core drift and no-noise scenarios (run live with `GROQ_API_KEY=... python tests/eval/run_eval.py` using `openai/gpt-oss-120b`):

| Fixture Case | Expected Stale | Actual Stale | Suspect | Result |
| --- | --- | --- | --- | --- |
| `01_default_value_changed` | Yes | Yes | Yes | TP — flagged default 30 → 60 |
| `02_parameter_renamed` | Yes | Yes | Yes | TP — flagged `user_id` → `account_id` |
| `03_function_removed` | Yes | Yes | Yes | TP — flagged removed `legacy_login` |
| `04_new_parameter_added` | Yes | Yes | Yes | TP — flagged missing `delimiter` param |
| `05_internal_refactor_same_behavior` | No | No | No | TN — filtered deterministically |
| `06_comment_only_change` | No | No | No | TN — filtered deterministically |
| `07_test_file_only_change` | No | No | No | TN — filtered deterministically |
| `08_doc_mentions_symbol_accurate` | No | No | Yes | TN — LLM verified accurate |

**Live Sanity Check:** `TP=4, FP=0, FN=0, TN=4` (8/8 expected verdicts on the 8-scenario sanity suite).

## Limitations & Roadmap (v1.1)
- **v1 Limitations:** Python source files only; Markdown documentation only; pure internal function-body logic changes are not flagged; fork PRs without secrets skip LLM verification gracefully.
- **v1.1 Roadmap:** Optional PDF report (`fpdf2`), internal behavior/body-logic change detection, and config-key / CLI-command detection.
