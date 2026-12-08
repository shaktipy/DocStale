"""Unit tests for docstale.matcher."""

from docstale.matcher import find_suspects
from docstale.models import DocSection, SymbolChange


def test_find_suspects_matches_and_groups() -> None:
    sec1 = DocSection(
        file="README.md",
        heading_path=["API"],
        start_line=1,
        end_line=10,
        text="Use `Config.load(timeout=30)`.",
        code_refs=["Config.load", "load", "timeout"],
    )
    sec2 = DocSection(
        file="README.md",
        heading_path=["Unrelated"],
        start_line=11,
        end_line=20,
        text="Nothing here.",
        code_refs=[],
    )
    c1 = SymbolChange(
        file="src/config.py",
        symbol="Config.load",
        kind="function",
        change_type="default",
        old_source="def load(timeout=30): ...",
        new_source="def load(timeout=60): ...",
        param_names=["timeout"],
    )
    c2 = SymbolChange(
        file="src/config.py",
        symbol="load",
        kind="function",
        change_type="signature",
        old_source="def load(): ...",
        new_source="def load(x): ...",
        param_names=["x"],
    )
    suspects = find_suspects([c1, c2], [sec1, sec2])
    assert len(suspects) == 1
    assert suspects[0].section == sec1
    assert len(suspects[0].changes) == 2


def test_find_suspects_sorts_by_match_strength() -> None:
    weak_sec = DocSection(
        file="README.md",
        heading_path=["Weak"],
        start_line=1,
        end_line=5,
        text="Mentions `timeout` only.",
        code_refs=["timeout"],
    )
    short_sec = DocSection(
        file="README.md",
        heading_path=["Short"],
        start_line=6,
        end_line=10,
        text="Mentions `load` only.",
        code_refs=["load"],
    )
    exact_sec = DocSection(
        file="README.md",
        heading_path=["Exact"],
        start_line=11,
        end_line=15,
        text="Mentions `Config.load`.",
        code_refs=["Config.load"],
    )
    change = SymbolChange(
        file="src/config.py",
        symbol="Config.load",
        kind="function",
        change_type="default",
        old_source="def load(timeout=30): ...",
        new_source="def load(timeout=60): ...",
        param_names=["timeout"],
    )
    suspects = find_suspects([change], [weak_sec, short_sec, exact_sec])
    assert [s.section.heading_path[0] for s in suspects] == ["Exact", "Short", "Weak"]
