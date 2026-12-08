# Design Decisions

1. **Default Gemini model (`gemini-2.5-flash`):** Set as `DEFAULT_MODEL` in `src/docstale/config.py` and `action.yml`. Easily overridden via the `model` action input.
2. **Fork PR handling (missing `gemini_api_key`):** `action.yml` sets `gemini_api_key` as `required: false` with empty default so GitHub Actions does not reject fork PRs before Python starts. `main.py` detects the missing key, writes a Job Summary notice, writes `docstale-report.json`, and exits `0` (FR-16).
3. **Parameter-name matching guard:** `change_detector.py` excludes `self` and `cls` from `param_names`, and `matcher.py` only matches `param_names` of length >= 2 on `signature`/`default` changes to avoid false-positive noise on single-letter parameters.
4. **Markdown heading & code ref extraction:** `doc_parser.py` tracks fenced code blocks (` ``` ` / `~~~`) during heading splitting so `#` comments inside code blocks are not mistaken for headings, and uses `markdown-it-py` to extract inline code spans and fenced blocks alongside bare identifiers.
5. **Module-level constant detection:** `change_detector.py` inspects top-level `Assign` (single `Name` target) and `AnnAssign` (`Name` target) nodes as `kind="constant"` and maps value changes to `change_type="default"`.
