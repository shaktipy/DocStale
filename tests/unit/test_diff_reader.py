"""Unit tests for docstale.diff_reader."""

from docstale.diff_reader import get_changed_doc_lines, get_changed_files, is_test_file


def test_is_test_file() -> None:
    assert is_test_file("tests/test_app.py") is True
    assert is_test_file("test/helper.py") is True
    assert is_test_file("pkg/tests/unit.py") is True
    assert is_test_file("src/test_utils.py") is True
    assert is_test_file("src/utils_test.py") is True
    assert is_test_file("src/docstale/config.py") is False


def test_get_changed_files_uses_merge_base_and_excludes_tests(monkeypatch) -> None:
    sample_diff = """diff --git a/src/app.py b/src/app.py
index 1111111..2222222 100644
--- a/src/app.py
+++ b/src/app.py
@@ -1 +1 @@
-def foo(a=1): pass
+def foo(a=2): pass
diff --git a/tests/test_app.py b/tests/test_app.py
index 1111111..2222222 100644
--- a/tests/test_app.py
+++ b/tests/test_app.py
@@ -1 +1 @@
-assert True
+assert False
diff --git a/README.md b/README.md
index 1111111..2222222 100644
--- a/README.md
+++ b/README.md
@@ -1 +1 @@
-old
+new
"""
    calls: list[list[str]] = []

    def fake_run_git(args: list[str]) -> str:
        calls.append(args)
        if args[0] == "merge-base":
            return "mbase123\n"
        if args[0] == "diff":
            assert args[-1] == "mbase123..head"
            return sample_diff
        if args[0] == "show":
            ref = args[1]
            if ref.startswith("mbase123:"):
                return "def foo(a=1): pass"
            return "def foo(a=2): pass"
        raise AssertionError(f"Unexpected git args: {args}")

    monkeypatch.setattr("docstale.diff_reader._run_git", fake_run_git)
    files = get_changed_files("base", "head")
    assert len(files) == 1
    assert files[0].path == "src/app.py"
    assert files[0].status == "modified"
    assert files[0].base_source == "def foo(a=1): pass"
    assert files[0].head_source == "def foo(a=2): pass"
    assert ["merge-base", "base", "head"] in calls


def test_get_changed_doc_lines(monkeypatch) -> None:
    sample_diff = """diff --git a/README.md b/README.md
index 1111111..2222222 100644
--- a/README.md
+++ b/README.md
@@ -1,2 +1,3 @@
 # Title
-Old line
+New line
+Extra line
"""

    def fake_run_git(args: list[str]) -> str:
        if args[0] == "merge-base":
            return "mbase\n"
        if args[0] == "diff":
            return sample_diff
        raise AssertionError(f"Unexpected git args: {args}")

    monkeypatch.setattr("docstale.diff_reader._run_git", fake_run_git)
    doc_lines = get_changed_doc_lines("base", "head")
    assert doc_lines == {"README.md": {1, 2, 3}}
