"""Unit tests for docstale.config."""

import json
from pathlib import Path

from docstale.config import DEFAULT_MODEL, load_settings


def test_load_settings_defaults(monkeypatch) -> None:
    monkeypatch.delenv("INPUT_GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("INPUT_GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("INPUT_DOCS_PATH", raising=False)
    monkeypatch.delenv("INPUT_MODEL", raising=False)
    monkeypatch.delenv("INPUT_COMMENT_WHEN_CLEAN", raising=False)
    monkeypatch.delenv("INPUT_MAX_SECTIONS", raising=False)
    monkeypatch.delenv("INPUT_FAIL_ON_STALE", raising=False)
    monkeypatch.delenv("GITHUB_EVENT_PATH", raising=False)

    settings = load_settings()
    assert settings.gemini_api_key is None
    assert settings.docs_path == ["README.md", "docs/"]
    assert settings.model == DEFAULT_MODEL
    assert settings.comment_when_clean is False
    assert settings.max_sections == 10
    assert settings.fail_on_stale is False


def test_load_settings_from_env_and_event(tmp_path: Path, monkeypatch) -> None:
    event_file = tmp_path / "event.json"
    event_file.write_text(
        json.dumps(
            {
                "pull_request": {
                    "number": 42,
                    "base": {"sha": "base123"},
                    "head": {"sha": "head456"},
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("INPUT_GEMINI_API_KEY", "AIza-test")
    monkeypatch.setenv("INPUT_GITHUB_TOKEN", "ghp-test")
    monkeypatch.setenv("INPUT_DOCS_PATH", "README.md, guide/")
    monkeypatch.setenv("INPUT_COMMENT_WHEN_CLEAN", "true")
    monkeypatch.setenv("INPUT_MAX_SECTIONS", "5")
    monkeypatch.setenv("INPUT_FAIL_ON_STALE", "true")
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event_file))

    settings = load_settings()
    assert settings.gemini_api_key == "AIza-test"
    assert settings.github_token == "ghp-test"
    assert settings.docs_path == ["README.md", "guide/"]
    assert settings.comment_when_clean is True
    assert settings.max_sections == 5
    assert settings.fail_on_stale is True
    assert settings.github_repository == "owner/repo"
    assert settings.pr_number == 42
    assert settings.base_sha == "base123"
    assert settings.head_sha == "head456"
