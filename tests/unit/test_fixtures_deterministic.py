"""Deterministic validation of accuracy fixtures (no network)."""

import json
from pathlib import Path

from docstale.change_detector import detect_changes
from docstale.diff_reader import is_test_file
from docstale.doc_parser import parse_docs
from docstale.matcher import find_suspects
from docstale.models import ChangedFile


def test_fixtures_deterministic_filtering(tmp_path: Path) -> None:
    fixtures_dir = Path(__file__).resolve().parent.parent / "fixtures"
    fixture_files = sorted(fixtures_dir.glob("*.json"))
    assert len(fixture_files) == 8

    for fpath in fixture_files:
        data = json.loads(fpath.read_text(encoding="utf-8"))
        changed_files = (
            []
            if is_test_file(data["file_path"])
            else [
                ChangedFile(
                    path=data["file_path"],
                    status="modified",
                    base_source=data["base_source"],
                    head_source=data["head_source"],
                )
            ]
        )
        changes = detect_changes(changed_files)
        doc = tmp_path / f"{data['name']}.md"
        doc.write_text(data["doc_markdown"], encoding="utf-8")
        sections = parse_docs([str(doc)])
        suspects = find_suspects(changes, sections)
        assert bool(suspects) is data["expected_suspect"], f"Failed fixture: {data['name']}"
