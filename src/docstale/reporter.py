"""Pure rendering functions for PR comments, Job Summaries, and JSON reports."""

import difflib
import re
from datetime import UTC, datetime
from pathlib import Path

from docstale.models import Report, ReportItem, ReviewSuggestion, Verdict

COMMENT_MARKER = "<!-- docstale -->"
_BACKTICK_RUN_RE = re.compile(r"`+")


def build_report(
    pr: int,
    commit: str,
    verdicts: list[Verdict],
    timestamp: datetime | None = None,
) -> Report:
    """Build a Report model from a list of Verdict objects."""
    ts = timestamp or datetime.now(UTC)
    items: list[ReportItem] = []
    checked = 0
    stale = 0
    skipped = 0

    for v in verdicts:
        if v.status == "skipped":
            skipped += 1
        else:
            checked += 1
        if v.stale and v.status == "ok":
            stale += 1

        heading = " > ".join(v.section.heading_path) or v.section.file
        primary = v.changes[0] if v.changes else None
        code_ref = ", ".join(f"{c.file}::{c.symbol}" for c in v.changes) if v.changes else ""
        change_type = primary.change_type if primary else "unknown"

        items.append(
            ReportItem(
                doc_file=v.section.file,
                section=heading,
                lines=[v.section.start_line, v.section.end_line],
                code_ref=code_ref,
                change_type=change_type,
                stale=v.stale,
                reason=v.reason,
                suggested_fix=v.suggested_fix,
                status=v.status,
            )
        )

    return Report(
        pr=pr,
        commit=commit,
        timestamp=ts,
        checked=checked,
        stale=stale,
        skipped=skipped,
        results=items,
    )


def _fence_for_content(content: str) -> str:
    max_run = max((len(m.group(0)) for m in _BACKTICK_RUN_RE.finditer(content)), default=0)
    return "`" * max(3, max_run + 1)


def _format_diff_block(original_text: str, suggested_fix: str) -> str:
    if not original_text:
        body = "\n".join(f"+ {line}" for line in suggested_fix.splitlines())
    else:
        diff_lines = list(
            difflib.unified_diff(
                original_text.splitlines(),
                suggested_fix.splitlines(),
                lineterm="",
                n=2,
            )
        )
        if len(diff_lines) > 2:
            body = "\n".join(diff_lines[2:])
        else:
            body = "\n".join(
                [
                    *(f"- {line}" for line in original_text.splitlines()),
                    *(f"+ {line}" for line in suggested_fix.splitlines()),
                ]
            )
    fence = _fence_for_content(body)
    return f"{fence}diff\n{body}\n{fence}"


def build_comment(
    report: Report,
    repository: str = "",
    server_url: str = "https://github.com",
    run_id: str = "",
    section_texts: dict[tuple[str, int, int], str] | None = None,
) -> str:
    """Render the PR comment markdown starting with the hidden DocStale marker."""
    short_sha = report.commit[:7] if report.commit else "unknown"
    run_link = (
        f"[Job Summary]({server_url}/{repository}/actions/runs/{run_id})"
        if repository and run_id
        else "Job Summary"
    )
    footer = f"\n---\n<sub>Checked commit `{short_sha}` • {run_link}</sub>"

    if report.stale == 0:
        error_count = sum(1 for r in report.results if r.status == "error")
        if error_count > 0:
            noun = "section" if error_count == 1 else "sections"
            return (
                f"{COMMENT_MARKER}\n"
                f"**DocStale**: no stale docs confirmed as of `{short_sha}`, "
                f"but {error_count} {noun} encountered verification errors "
                f"(see Job Summary).{footer}\n"
            )
        return f"{COMMENT_MARKER}\n**DocStale**: no stale docs as of `{short_sha}`.{footer}\n"

    noun = "section" if report.stale == 1 else "sections"
    lines: list[str] = [
        COMMENT_MARKER,
        f"## DocStale: {report.stale} stale doc {noun} found.",
        "",
    ]

    texts = section_texts or {}
    for item in report.results:
        if not item.stale:
            continue
        start_line, end_line = item.lines[0], item.lines[1]
        if repository and report.commit:
            file_url = (
                f"{server_url}/{repository}/blob/{report.commit}/{item.doc_file}"
                f"#L{start_line}-L{end_line}"
            )
            loc = f"[`{item.doc_file}` (L{start_line}–L{end_line})]({file_url})"
        else:
            loc = f"`{item.doc_file}` (L{start_line}–L{end_line})"

        lines.append(f"### {item.section}")
        lines.append(f"- **File:** {loc}")
        lines.append(f"- **Trigger:** `{item.code_ref}` (`{item.change_type}`)")
        lines.append(f"- **Reason:** {item.reason}")
        if item.suggested_fix:
            orig = texts.get((item.doc_file, start_line, end_line), "")
            lines.append("- **Suggested fix:**")
            lines.append(_format_diff_block(orig, item.suggested_fix))
        lines.append("")

    lines.append(footer.lstrip("\n"))
    return "\n".join(lines)


def build_summary(
    report: Report,
    notice: str | None = None,
    warnings: list[str] | None = None,
) -> str:
    """Render the GitHub Actions Job Summary markdown."""
    lines: list[str] = ["## DocStale Summary", ""]

    if notice and not report.results:
        lines.append(notice)
        if warnings:
            lines.extend(["", "### Warnings", *[f"- {w}" for w in warnings]])
        return "\n".join(lines) + "\n"

    verified_accurate = sum(1 for r in report.results if r.status == "ok" and not r.stale)
    errors = sum(1 for r in report.results if r.status == "error")

    lines.append(
        f"- **Checked:** {report.checked} | "
        f"**Verified accurate:** {verified_accurate} | "
        f"**Stale:** {report.stale} | "
        f"**Skipped:** {report.skipped} | "
        f"**Errors:** {errors}"
    )
    lines.append("")

    if report.results:
        lines.append("| Doc Section | Code Symbol | Verdict | Reason |")
        lines.append("| --- | --- | --- | --- |")
        for item in report.results:
            if item.status == "skipped":
                verdict_label = "skipped (limit reached)"
            elif item.status == "error":
                verdict_label = "error"
            elif item.stale:
                verdict_label = "stale"
            else:
                verdict_label = "verified accurate"
            reason_clean = item.reason.replace("\n", " ").replace("|", "\\|")
            lines.append(
                f"| `{item.doc_file}` ({item.section}) | `{item.code_ref}` | "
                f"{verdict_label} | {reason_clean} |"
            )
    else:
        lines.append(notice or "No doc-relevant changes.")

    skipped_items = [r for r in report.results if r.status == "skipped"]
    if skipped_items:
        lines.extend(["", "### Skipped (limit reached)"])
        for item in skipped_items:
            lines.append(f"- `{item.doc_file}` ({item.section})")

    if warnings:
        lines.extend(["", "### Warnings", *[f"- {w}" for w in warnings]])

    return "\n".join(lines) + "\n"


def write_json(report: Report, path: str | Path) -> None:
    """Write the Report model as formatted JSON to the given path."""
    target = Path(path)
    target.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")


def build_suggestions(
    verdicts: list[Verdict],
    changed_doc_lines: dict[str, set[int]],
) -> list[ReviewSuggestion]:
    """Build GitHub suggestion blocks for stale sections whose lines are in the PR diff."""
    if not changed_doc_lines:
        return []

    suggestions: list[ReviewSuggestion] = []
    for verdict in verdicts:
        if not verdict.stale or verdict.status != "ok" or not verdict.suggested_fix:
            continue

        norm_path = verdict.section.file.replace("\\", "/").lstrip("./")
        diff_lines = changed_doc_lines.get(norm_path)
        if not diff_lines:
            continue

        start = verdict.section.start_line
        end = verdict.section.end_line
        if start <= 0 or end < start:
            continue
        if not all(ln in diff_lines for ln in range(start, end + 1)):
            continue

        fence = _fence_for_content(verdict.suggested_fix)
        body = (
            f"**DocStale:** {verdict.reason}\n\n{fence}suggestion\n{verdict.suggested_fix}\n{fence}"
        )
        suggestions.append(
            ReviewSuggestion(
                path=norm_path,
                start_line=start,
                end_line=end,
                body=body,
            )
        )

    return suggestions
