"""Unit tests for docstale.main."""

import json
from pathlib import Path

from docstale.config import Settings
from docstale.main import run, run_pipeline
from docstale.models import ChangedFile
from docstale.reporter import COMMENT_MARKER


class FakeGitHub:
    def __init__(self, has_existing: bool = False) -> None:
        self.has_existing = has_existing
        self.comments: list[str] = []
        self.suggestions: list = []

    def has_comment(self, pr_number: int) -> bool:
        return self.has_existing

    def upsert_comment(self, pr_number: int, body: str) -> None:
        self.comments.append(body)
        self.has_existing = True

    def post_suggestions(self, pr_number: int, suggestions: list) -> None:
        self.suggestions.extend(suggestions)


class FakeLLM:
    def __init__(self, response: str) -> None:
        self._response = response
        self.calls = 0

    def complete_json(self, system: str, user: str) -> str:
        self.calls += 1
        return self._response


def test_run_handles_load_settings_error_gracefully(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    summary = tmp_path / "summary.md"
    output = tmp_path / "output.txt"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("INPUT_MAX_SECTIONS", "not-an-int")

    code = run()
    assert code == 0
    assert "failed to load settings" in summary.read_text(encoding="utf-8")
    assert "stale_count=0" in output.read_text(encoding="utf-8")
    assert (tmp_path / "docstale-report.json").is_file()


def test_fork_pr_missing_api_key_exits_zero(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    summary = tmp_path / "summary.md"
    output = tmp_path / "output.txt"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))

    code = run_pipeline(Settings(groq_api_key=None, pr_number=10, head_sha="abc1234"))
    assert code == 0
    assert "fork PRs" in summary.read_text(encoding="utf-8")
    assert "stale_count=0" in output.read_text(encoding="utf-8")
    assert (tmp_path / "docstale-report.json").is_file()


def test_clean_state_updates_existing_comment_only(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    doc = tmp_path / "README.md"
    doc.write_text("# API\nUses `greet()`.\n", encoding="utf-8")

    monkeypatch.setattr(
        "docstale.main.get_changed_files",
        lambda b, h: [
            ChangedFile(
                path="app.py",
                status="modified",
                base_source="def greet(x=1): pass",
                head_source="def greet(x=2): pass",
            )
        ],
    )

    gh_no_existing = FakeGitHub(has_existing=False)
    llm = FakeLLM('{"stale": false, "reason": "Still accurate.", "suggested_fix": null}')
    settings = Settings(
        groq_api_key="gsk-test",
        docs_path=[str(doc)],
        pr_number=5,
        base_sha="base",
        head_sha="head123",
        comment_when_clean=False,
    )
    assert run_pipeline(settings, llm=llm, gh=gh_no_existing) == 0
    assert gh_no_existing.comments == []

    gh_existing = FakeGitHub(has_existing=True)
    assert run_pipeline(settings, llm=llm, gh=gh_existing) == 0
    assert len(gh_existing.comments) == 1
    assert COMMENT_MARKER in gh_existing.comments[0]
    assert "no stale docs" in gh_existing.comments[0]


def test_stale_doc_posts_comment_and_respects_fail_on_stale(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    doc = tmp_path / "README.md"
    doc.write_text("# API\nUses `greet(x=1)`.\n", encoding="utf-8")

    monkeypatch.setattr(
        "docstale.main.get_changed_files",
        lambda b, h: [
            ChangedFile(
                path="app.py",
                status="modified",
                base_source="def greet(x=1): pass",
                head_source="def greet(x=2): pass",
            )
        ],
    )

    gh = FakeGitHub()
    llm = FakeLLM(
        json.dumps(
            {
                "stale": True,
                "reason": "Default changed from 1 to 2.",
                "suggested_fix": "# API\nUses `greet(x=2)`.",
            }
        )
    )
    monkeypatch.setattr(
        "docstale.main.get_changed_doc_lines",
        lambda b, h: {str(doc).replace("\\", "/").lstrip("./"): {1, 2}},
    )
    settings = Settings(
        groq_api_key="gsk-test",
        docs_path=[str(doc)],
        pr_number=5,
        base_sha="base",
        head_sha="head123",
        fail_on_stale=True,
    )
    code = run_pipeline(settings, llm=llm, gh=gh)
    assert code == 1
    assert len(gh.comments) == 1
    assert "1 stale doc section found" in gh.comments[0]
    assert len(gh.suggestions) == 1
    assert "```suggestion" in gh.suggestions[0].body
