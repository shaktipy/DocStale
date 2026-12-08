"""GitHub API client (the only module using PyGithub)."""

from typing import Any, Protocol

from github import Auth, Github

from docstale.reporter import COMMENT_MARKER


class GitHubClient(Protocol):
    """Protocol for GitHub PR comment operations."""

    def has_comment(self, pr_number: int) -> bool:
        """Return True if an existing DocStale comment exists on the PR."""
        ...

    def upsert_comment(self, pr_number: int, body: str) -> None:
        """Create or update the DocStale PR comment."""
        ...


def upsert_comment(pr: Any, body: str) -> None:
    """Find an existing PR comment containing the DocStale marker and edit it, or create one."""
    for comment in pr.get_issue_comments():
        if COMMENT_MARKER in (comment.body or ""):
            comment.edit(body)
            return
    pr.create_issue_comment(body)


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
