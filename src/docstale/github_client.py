"""GitHub API client (the only module using PyGithub)."""

import logging
from typing import Any, Protocol

from github import Auth, Github

from docstale.models import ReviewSuggestion
from docstale.reporter import COMMENT_MARKER

logger = logging.getLogger(__name__)


class GitHubClient(Protocol):
    """Protocol for GitHub PR comment and review suggestion operations."""

    def has_comment(self, pr_number: int) -> bool:
        """Return True if an existing DocStale comment exists on the PR."""
        ...

    def upsert_comment(self, pr_number: int, body: str) -> None:
        """Create or update the DocStale PR comment."""
        ...

    def post_suggestions(self, pr_number: int, suggestions: list[ReviewSuggestion]) -> None:
        """Post inline review suggestion comments on lines present in the PR diff."""
        ...


def upsert_comment(pr: Any, body: str) -> None:
    """Find an existing PR comment containing the DocStale marker and edit it, or create one."""
    for comment in pr.get_issue_comments():
        if COMMENT_MARKER in (comment.body or ""):
            comment.edit(body)
            return
    pr.create_issue_comment(body)


def post_suggestions(
    pr: Any,
    suggestions: list[ReviewSuggestion],
    commit: Any | None = None,
) -> None:
    """Post GitHub suggestion review comments; silently ignore API rejections per item."""
    if not suggestions:
        return
    target_commit = commit
    if target_commit is None:
        commits = list(pr.get_commits())
        if not commits:
            return
        target_commit = commits[-1]

    for suggestion in suggestions:
        try:
            kwargs: dict[str, Any] = {
                "body": suggestion.body,
                "commit": target_commit,
                "path": suggestion.path,
                "line": suggestion.end_line,
            }
            if suggestion.start_line < suggestion.end_line:
                kwargs["start_line"] = suggestion.start_line
                kwargs["start_side"] = "RIGHT"
                kwargs["side"] = "RIGHT"
            pr.create_review_comment(**kwargs)
        except Exception as exc:
            logger.warning(
                "Could not post review suggestion for %s:%d-%d (%s); falling back to main comment",
                suggestion.path,
                suggestion.start_line,
                suggestion.end_line,
                exc,
            )


class PyGithubClient:
    """PyGithub implementation of GitHubClient."""

    def __init__(self, token: str, repository: str) -> None:
        self._gh = Github(auth=Auth.Token(token))
        self._repo = self._gh.get_repo(repository)

    def has_comment(self, pr_number: int) -> bool:
        """Return True if an existing DocStale comment exists on the PR."""
        pr = self._repo.get_pull(pr_number)
        return any(COMMENT_MARKER in (c.body or "") for c in pr.get_issue_comments())

    def upsert_comment(self, pr_number: int, body: str) -> None:
        """Create or update the DocStale PR comment."""
        pr = self._repo.get_pull(pr_number)
        upsert_comment(pr, body)

    def post_suggestions(self, pr_number: int, suggestions: list[ReviewSuggestion]) -> None:
        """Post inline review suggestion comments on lines present in the PR diff."""
        if not suggestions:
            return
        pr = self._repo.get_pull(pr_number)
        commit = self._repo.get_commit(pr.head.sha)
        post_suggestions(pr, suggestions, commit=commit)
