"""Configuration loader reading GitHub Action inputs and event context."""

import json
import os
from pathlib import Path

from pydantic import BaseModel, Field

DEFAULT_MODEL = "gemini-2.5-flash"
DEFAULT_DOCS_PATH = ["README.md", "docs/"]


class Settings(BaseModel):
    """Runtime settings for a single DocStale execution."""

    gemini_api_key: str | None = None
    github_token: str | None = None
    docs_path: list[str] = Field(default_factory=lambda: list(DEFAULT_DOCS_PATH))
    model: str = DEFAULT_MODEL
    comment_when_clean: bool = False
    max_sections: int = 10
    fail_on_stale: bool = False
    github_repository: str = ""
    pr_number: int = 0
    base_sha: str = ""
    head_sha: str = ""
    run_id: str = ""
    server_url: str = "https://github.com"


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(value: str | None, default: int) -> int:
    if value is None or value.strip() == "":
        return default
    parsed = int(value.strip())
    if parsed < 0:
        raise ValueError(f"Expected non-negative integer, got {parsed}")
    return parsed


def _parse_docs_path(value: str | None) -> list[str]:
    if value is None or value.strip() == "":
        return list(DEFAULT_DOCS_PATH)
    paths = [item.strip() for item in value.split(",") if item.strip()]
    return paths if paths else list(DEFAULT_DOCS_PATH)


def _read_pr_context(event_path: str | None) -> tuple[int, str, str]:
    if not event_path:
        return 0, "", ""
    path = Path(event_path)
    if not path.is_file():
        return 0, "", ""
    payload = json.loads(path.read_text(encoding="utf-8"))
    pr_data = payload.get("pull_request") or {}
    pr_number = int(pr_data.get("number") or payload.get("number") or 0)
    base_sha = str((pr_data.get("base") or {}).get("sha") or "")
    head_sha = str((pr_data.get("head") or {}).get("sha") or "")
    return pr_number, base_sha, head_sha


def load_settings() -> Settings:
    """Read action inputs (INPUT_*) and GitHub context into a validated Settings model."""
    api_key = (os.environ.get("INPUT_GEMINI_API_KEY") or "").strip() or None
    github_token = (
        os.environ.get("INPUT_GITHUB_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    ).strip() or None
    docs_path = _parse_docs_path(os.environ.get("INPUT_DOCS_PATH"))
    model = (os.environ.get("INPUT_MODEL") or "").strip() or DEFAULT_MODEL
    comment_when_clean = _parse_bool(os.environ.get("INPUT_COMMENT_WHEN_CLEAN"), False)
    max_sections = _parse_int(os.environ.get("INPUT_MAX_SECTIONS"), 10)
    fail_on_stale = _parse_bool(os.environ.get("INPUT_FAIL_ON_STALE"), False)

    github_repository = (os.environ.get("GITHUB_REPOSITORY") or "").strip()
    run_id = (os.environ.get("GITHUB_RUN_ID") or "").strip()
    server_url = (os.environ.get("GITHUB_SERVER_URL") or "https://github.com").strip().rstrip("/")
    pr_number, base_sha, head_sha = _read_pr_context(os.environ.get("GITHUB_EVENT_PATH"))

    return Settings(
        gemini_api_key=api_key,
        github_token=github_token,
        docs_path=docs_path,
        model=model,
        comment_when_clean=comment_when_clean,
        max_sections=max_sections,
        fail_on_stale=fail_on_stale,
        github_repository=github_repository,
        pr_number=pr_number,
        base_sha=base_sha,
        head_sha=head_sha,
        run_id=run_id,
        server_url=server_url,
    )
