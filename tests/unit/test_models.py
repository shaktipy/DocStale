"""Unit tests for docstale.models."""

from datetime import UTC, datetime

from docstale.models import ChangedFile, DocSection, Report, ReportItem, SymbolChange


def test_models_roundtrip() -> None:
    cf = ChangedFile(path="src/app.py", status="modified", base_source="x=1", head_source="x=2")
    sc = SymbolChange(
        file="src/app.py",
        symbol="x",
        kind="constant",
        change_type="default",
        old_source="x=1",
        new_source="x=2",
    )
    ds = DocSection(
        file="README.md",
        heading_path=["Config"],
        start_line=1,
        end_line=5,
        text="## Config\n`x` is 1",
        code_refs=["x"],
    )
    report = Report(
        pr=1,
        commit="abc",
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
        checked=1,
        stale=0,
        skipped=0,
        results=[
            ReportItem(
                doc_file=ds.file,
                section="Config",
                lines=[1, 5],
                code_ref="src/app.py::x",
                change_type="default",
                stale=False,
                reason="accurate",
                status="ok",
            )
        ],
    )
    assert cf.status == "modified"
    assert sc.param_names == []
    assert report.results[0].doc_file == "README.md"
