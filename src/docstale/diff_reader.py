"""Git diff reader that extracts changed Python files and their base/head source."""

import logging
import subprocess
from pathlib import PurePosixPath

from unidiff import PatchSet

from docstale.models import ChangedFile

logger = logging.getLogger(__name__)


def is_test_file(path: str) -> bool:
    """Return True if the path points to a Python test file or test directory."""
    pure = PurePosixPath(path.replace("\\", "/"))
    parts = {part.lower() for part in pure.parts[:-1]}
    if "tests" in parts or "test" in parts:
        return True
    name = pure.name.lower()
    return name.startswith("test_") or name.endswith("_test.py")


def _run_git(args: list[str]) -> str:
    result = subprocess.run(
        ["git", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return result.stdout


def _git_show(sha: str, path: str) -> str | None:
    try:
        return _run_git(["show", f"{sha}:{path}"])
    except subprocess.CalledProcessError:
        logger.warning("Could not read %s at %s", path, sha)
        return None


def _strip_diff_prefix(path: str) -> str:
    if path.startswith(("a/", "b/")):
        return path[2:]
    return path


def _resolve_merge_base(base_sha: str, head_sha: str) -> str:
    try:
        merge_base = _run_git(["merge-base", base_sha, head_sha]).strip()
        return merge_base or base_sha
    except subprocess.CalledProcessError:
        logger.warning("git merge-base failed for %s and %s; using base_sha", base_sha, head_sha)
        return base_sha


def get_changed_files(base_sha: str, head_sha: str) -> list[ChangedFile]:
    """Run git diff between merge-base and head_sha and return changed non-test .py files."""
    if not base_sha or not head_sha:
        return []

    effective_base = _resolve_merge_base(base_sha, head_sha)
    diff_text = _run_git(["diff", "--no-color", "--unified=3", f"{effective_base}..{head_sha}"])
    patch = PatchSet(diff_text)
    changed_files: list[ChangedFile] = []

    for patched_file in patch:
        target_path = _strip_diff_prefix(patched_file.target_file)
        source_path = _strip_diff_prefix(patched_file.source_file)
        effective_path = source_path if patched_file.is_removed_file else target_path

        if not effective_path.endswith(".py"):
            continue
        if is_test_file(effective_path):
            continue

        if patched_file.is_added_file:
            status = "added"
            base_source = None
            head_source = _git_show(head_sha, target_path)
        elif patched_file.is_removed_file:
            status = "deleted"
            base_source = _git_show(effective_base, source_path)
            head_source = None
        elif patched_file.is_rename:
            status = "renamed"
            base_source = _git_show(effective_base, source_path)
            head_source = _git_show(head_sha, target_path)
        else:
            status = "modified"
            base_source = _git_show(effective_base, source_path)
            head_source = _git_show(head_sha, target_path)

        changed_files.append(
            ChangedFile(
                path=effective_path,
                status=status,
                base_source=base_source,
                head_source=head_source,
            )
        )

    return changed_files


def get_changed_doc_lines(base_sha: str, head_sha: str) -> dict[str, set[int]]:
    """Return target line numbers in the PR diff for changed Markdown files."""
    if not base_sha or not head_sha:
        return {}

    effective_base = _resolve_merge_base(base_sha, head_sha)
    diff_text = _run_git(["diff", "--no-color", "--unified=3", f"{effective_base}..{head_sha}"])
    patch = PatchSet(diff_text)
    doc_lines: dict[str, set[int]] = {}

    for patched_file in patch:
        if patched_file.is_removed_file:
            continue
        target_path = _strip_diff_prefix(patched_file.target_file)
        if not target_path.lower().endswith(".md"):
            continue

        lines: set[int] = set()
        for hunk in patched_file:
            for line in hunk:
                if line.target_line_no is not None and not line.is_removed:
                    lines.add(line.target_line_no)
        if lines:
            doc_lines[target_path] = lines

    return doc_lines
