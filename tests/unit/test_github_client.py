"""Unit tests for docstale.github_client."""

from docstale.github_client import post_suggestions, upsert_comment
from docstale.models import ReviewSuggestion
from docstale.reporter import COMMENT_MARKER


class FakeComment:
    def __init__(self, body: str) -> None:
        self.body = body
        self.edited_with: str | None = None

    def edit(self, body: str) -> None:
        self.edited_with = body
        self.body = body


class FakePR:
    def __init__(self, comments: list[FakeComment], fail_review: bool = False) -> None:
        self._comments = comments
        self.created: list[str] = []
        self.review_comments: list[dict] = []
        self._fail_review = fail_review

    def get_issue_comments(self) -> list[FakeComment]:
        return self._comments

    def create_issue_comment(self, body: str) -> None:
        self.created.append(body)
        self._comments.append(FakeComment(body))

    def get_commits(self) -> list[str]:
        return ["commit-sha"]

    def create_review_comment(self, **kwargs) -> None:
        if self._fail_review:
            raise RuntimeError("422 Validation Failed")
        self.review_comments.append(kwargs)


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


def test_post_suggestions_multiline_and_single_line() -> None:
    pr = FakePR([])
    suggestions = [
        ReviewSuggestion(path="README.md", start_line=1, end_line=3, body="```suggestion\na\n```"),
        ReviewSuggestion(path="docs/a.md", start_line=5, end_line=5, body="```suggestion\nb\n```"),
    ]
    post_suggestions(pr, suggestions)
    assert len(pr.review_comments) == 2
    assert pr.review_comments[0]["start_line"] == 1
    assert pr.review_comments[0]["line"] == 3
    assert "start_line" not in pr.review_comments[1]
    assert pr.review_comments[1]["line"] == 5


def test_post_suggestions_falls_back_silently_on_error() -> None:
    pr = FakePR([], fail_review=True)
    suggestions = [
        ReviewSuggestion(path="README.md", start_line=1, end_line=2, body="```suggestion\na\n```")
    ]
    post_suggestions(pr, suggestions)
    assert pr.review_comments == []
