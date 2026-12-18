"""Unit tests for docstale.reporter."""

from datetime import UTC, datetime
from pathlib import Path

from docstale.models import DocSection, SymbolChange, Verdict
from docstale.reporter import (
    COMMENT_MARKER,
    build_comment,
    build_report,
    build_suggestions,
    build_summary,
    write_json,
)


def test_reporter_comment_summary_and_json(tmp_path: Path) -> None:
    sec = DocSection(
        file="docs/config.md",
        heading_path=["Config", "Timeout"],
        start_line=10,
        end_line=15,
        text="Default timeout is 30.",
        code_refs=["timeout"],
    )
    change = SymbolChange(
        file="src/config.py",
        symbol="load_settings",
        kind="function",
        change_type="default",
        old_source="def load_settings(timeout=30): ...",
        new_source="def load_settings(timeout=60): ...",
    )
    verdict = Verdict(
        section=sec,
        changes=[change],
        stale=True,
        reason="Default timeout changed from 30 to 60.",
        suggested_fix="Default timeout is 60.",
        status="ok",
    )
    report = build_report(
        pr=42,
        commit="a1b2c3d4",
        verdicts=[verdict],
        timestamp=datetime(2026, 12, 9, 10, 30, tzinfo=UTC),
    )

    comment = build_comment(
        report,
        repository="owner/repo",
        run_id="99",
        section_texts={("docs/config.md", 10, 15): sec.text},
    )
    assert comment.startswith(COMMENT_MARKER)
    assert "1 stale doc section found" in comment
    assert "```diff" in comment

    summary = build_summary(report)
    assert "**Stale:** 1" in summary
    assert "docs/config.md" in summary

    out = tmp_path / "docstale-report.json"
    write_json(report, out)
    assert out.is_file()
    assert '"stale": 1' in out.read_text(encoding="utf-8")


def test_clean_comment_marker() -> None:
    report = build_report(pr=1, commit="abcdef123", verdicts=[])
    comment = build_comment(report)
    assert comment.startswith(COMMENT_MARKER)
    assert "no stale docs as of `abcdef1`" in comment


def test_clean_comment_mentions_errors() -> None:
    sec = DocSection(
        file="README.md",
        heading_path=["API"],
        start_line=1,
        end_line=3,
        text="# API\n`fn()`",
        code_refs=["fn"],
    )
    verdict = Verdict(
        section=sec,
        changes=[],
        stale=False,
        reason="LLM error",
        status="error",
    )
    report = build_report(pr=1, commit="abcdef123", verdicts=[verdict])
    comment = build_comment(report)
    assert comment.startswith(COMMENT_MARKER)
    assert "1 section encountered verification errors" in comment


def test_diff_fence_longer_than_content_backticks() -> None:
    sec = DocSection(
        file="README.md",
        heading_path=["Usage"],
        start_line=1,
        end_line=5,
        text="## Usage\n```python\nfoo(x=1)\n```",
        code_refs=["foo"],
    )
    verdict = Verdict(
        section=sec,
        changes=[],
        stale=True,
        reason="Default changed.",
        suggested_fix="## Usage\n```python\nfoo(x=2)\n```",
        status="ok",
    )
    report = build_report(pr=1, commit="abcdef1", verdicts=[verdict])
    comment = build_comment(report, section_texts={("README.md", 1, 5): sec.text})
    assert "````diff" in comment
    assert "\n````" in comment


def test_build_suggestions_filters_to_changed_lines() -> None:
    sec_in_diff = DocSection(
        file="docs/api.md",
        heading_path=["API"],
        start_line=10,
        end_line=12,
        text="# API\n`foo(1)`",
        code_refs=["foo"],
    )
    sec_outside_diff = DocSection(
        file="README.md",
        heading_path=["Intro"],
        start_line=1,
        end_line=3,
        text="# Intro\n`foo(1)`",
        code_refs=["foo"],
    )
    verdicts = [
        Verdict(
            section=sec_in_diff,
            changes=[],
            stale=True,
            reason="Default changed.",
            suggested_fix="# API\n`foo(2)`",
            status="ok",
        ),
        Verdict(
            section=sec_outside_diff,
            changes=[],
            stale=True,
            reason="Default changed.",
            suggested_fix="# Intro\n`foo(2)`",
            status="ok",
        ),
    ]
    suggestions = build_suggestions(verdicts, {"docs/api.md": {10, 11, 12}})
    assert len(suggestions) == 1
    assert suggestions[0].path == "docs/api.md"
    assert suggestions[0].start_line == 10
    assert suggestions[0].end_line == 12
    assert "```suggestion\n# API\n`foo(2)`\n```" in suggestions[0].body
