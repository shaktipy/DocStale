"""Unit tests for docstale.github_client."""

from docstale.github_client import upsert_comment
from docstale.reporter import COMMENT_MARKER


class FakeComment:
    def __init__(self, body: str) -> None:
        self.body = body
        self.edited_with: str | None = None

    def edit(self, body: str) -> None:
        self.edited_with = body
        self.body = body


class FakePR:
    def __init__(self, comments: list[FakeComment]) -> None:
        self._comments = comments
        self.created: list[str] = []

    def get_issue_comments(self) -> list[FakeComment]:
        return self._comments

    def create_issue_comment(self, body: str) -> None:
        self.created.append(body)
        self._comments.append(FakeComment(body))


def test_upsert_comment_creates_when_absent() -> None:
    pr = FakePR([FakeComment("unrelated")])
    upsert_comment(pr, f"{COMMENT_MARKER}\nHello")
    assert len(pr.created) == 1


def test_upsert_comment_edits_when_present() -> None:
    existing = FakeComment(f"{COMMENT_MARKER}\nOld")
    pr = FakePR([existing])
    upsert_comment(pr, f"{COMMENT_MARKER}\nNew")
    assert pr.created == []
    assert existing.edited_with == f"{COMMENT_MARKER}\nNew"
