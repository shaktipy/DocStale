"""Unit tests for docstale.change_detector."""

from docstale.change_detector import detect_changes
from docstale.models import ChangedFile


def test_comment_and_whitespace_changes_ignored() -> None:
    base = "def greet(name: str = 'world') -> str:\n    return f'hi {name}'\n"
    head = "# updated comment\ndef greet(name: str = 'world') -> str:\n\n    return f'hi {name}'\n"
    changes = detect_changes(
        [ChangedFile(path="app.py", status="modified", base_source=base, head_source=head)]
    )
    assert changes == []


def test_pure_body_logic_change_ignored() -> None:
    base = "def calc(x: int) -> int:\n    return x + 1\n"
    head = "def calc(x: int) -> int:\n    y = x * 2\n    return y\n"
    changes = detect_changes(
        [ChangedFile(path="app.py", status="modified", base_source=base, head_source=head)]
    )
    assert changes == []


def test_default_signature_decorator_docstring_and_removal() -> None:
    base = (
        "TIMEOUT = 30\n"
        "def connect(host: str, timeout: int = 30) -> None:\n"
        '    """Connect."""\n'
        "    pass\n\n"
        "def old_fn() -> None:\n"
        "    pass\n"
    )
    head = (
        "TIMEOUT = 60\n"
        "def connect(host: str, timeout: int = 60) -> None:\n"
        '    """Connect."""\n'
        "    pass\n\n"
        "def new_fn(x: int) -> int:\n"
        "    return x\n"
    )
    changes = detect_changes(
        [ChangedFile(path="net.py", status="modified", base_source=base, head_source=head)]
    )
    by_sym = {c.symbol: c for c in changes}
    assert by_sym["TIMEOUT"].change_type == "default"
    assert by_sym["connect"].change_type == "default"
    assert "timeout" in by_sym["connect"].param_names
    assert by_sym["old_fn"].change_type == "removed"
    assert by_sym["new_fn"].change_type == "added"


def test_syntax_error_file_skipped() -> None:
    changes = detect_changes(
        [
            ChangedFile(
                path="broken.py",
                status="modified",
                base_source="def ok(): pass",
                head_source="def broken(:",
            )
        ]
    )
    assert changes == []
