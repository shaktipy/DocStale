"""Unit tests for docstale.doc_parser."""

from pathlib import Path

from docstale.doc_parser import parse_docs


def test_parse_docs_heading_paths_and_fences(tmp_path: Path) -> None:
    doc = tmp_path / "guide.md"
    doc.write_text(
        "# Configuration\n"
        "Intro text.\n\n"
        "## Environment Variables\n"
        "Call `load_settings(timeout=30)`.\n\n"
        "```python\n"
        "# not a heading\n"
        "client = Config.load()\n"
        "```\n",
        encoding="utf-8",
    )
    sections = parse_docs([str(doc)])
    assert len(sections) == 2
    assert sections[0].heading_path == ["Configuration"]
    assert sections[0].start_line == 1
    assert sections[0].end_line == 3

    assert sections[1].heading_path == ["Configuration", "Environment Variables"]
    assert sections[1].start_line == 4
    assert sections[1].end_line == 10
    assert "load_settings" in sections[1].code_refs
    assert "Config.load" in sections[1].code_refs
    assert "load" in sections[1].code_refs


def test_bare_prose_identifier_filtering(tmp_path: Path) -> None:
    doc = tmp_path / "prose.md"
    doc.write_text(
        "# Overview\n"
        "Configuration is simple. Use snake_case or ConfigLoader or greet(x) or `inline_sym`.\n",
        encoding="utf-8",
    )
    sections = parse_docs([str(doc)])
    refs = set(sections[0].code_refs)
    assert "snake_case" in refs
    assert "ConfigLoader" in refs
    assert "greet" in refs
    assert "inline_sym" in refs
    assert "Configuration" not in refs
    assert "simple" not in refs
