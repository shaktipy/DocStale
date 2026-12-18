"""Entrypoint orchestrating the DocStale pipeline."""

import logging
import os
import sys
from pathlib import Path

from docstale.change_detector import detect_changes
from docstale.config import Settings, load_settings
from docstale.diff_reader import get_changed_doc_lines, get_changed_files
from docstale.doc_parser import parse_docs
from docstale.github_client import GitHubClient, PyGithubClient
from docstale.llm import GroqClient, LLMClient, redact_secret
from docstale.matcher import find_suspects
from docstale.models import Report
from docstale.reporter import (
    build_comment,
    build_report,
    build_suggestions,
    build_summary,
    write_json,
)
from docstale.verifier import verify

logging.basicConfig(
    level=logging.INFO,
    format="[docstale] %(levelname)s %(message)s",
)
logger = logging.getLogger(__name__)

REPORT_FILENAME = "docstale-report.json"


def _write_step_summary(markdown: str) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with Path(summary_path).open("a", encoding="utf-8") as fh:
            fh.write(markdown)


def _write_outputs(stale_count: int, checked_count: int, report_path: str) -> None:
    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with Path(output_path).open("a", encoding="utf-8") as fh:
            fh.write(f"stale_count={stale_count}\n")
            fh.write(f"checked_count={checked_count}\n")
            fh.write(f"report_path={report_path}\n")


def _handle_clean_comment(
    gh: GitHubClient | None,
    settings: Settings,
    report: Report,
    warnings: list[str],
) -> None:
    if gh is None or settings.pr_number <= 0:
        return
    try:
        if settings.comment_when_clean or gh.has_comment(settings.pr_number):
            body = build_comment(
                report,
                repository=settings.github_repository,
                server_url=settings.server_url,
                run_id=settings.run_id,
            )
            gh.upsert_comment(settings.pr_number, body)
    except Exception as exc:
        msg = f"Failed to update clean PR comment: {exc}"
        logger.warning(msg)
        warnings.append(msg)


def run_pipeline(
    settings: Settings,
    llm: LLMClient | None = None,
    gh: GitHubClient | None = None,
) -> int:
    """Execute the DocStale pipeline with optional injected LLM and GitHub clients."""
    warnings: list[str] = []

    if not settings.groq_api_key and llm is None:
        notice = (
            "Groq API key is not available (common on fork PRs where repository secrets "
            "are withheld). Skipping DocStale verification."
        )
        logger.info(notice)
        report = build_report(pr=settings.pr_number, commit=settings.head_sha, verdicts=[])
        write_json(report, REPORT_FILENAME)
        _write_step_summary(build_summary(report, notice=notice))
        _write_outputs(0, 0, REPORT_FILENAME)
        return 0

    if (
        gh is None
        and settings.github_token
        and settings.github_repository
        and settings.pr_number > 0
    ):
        try:
            gh = PyGithubClient(settings.github_token, settings.github_repository)
        except Exception as exc:
            msg = f"Failed to initialize GitHub client: {exc}"
            logger.warning(msg)
            warnings.append(msg)

    try:
        changed_files = get_changed_files(settings.base_sha, settings.head_sha)
        logger.info("Stage 1 diff_reader: %d changed Python file(s)", len(changed_files))

        changes = detect_changes(changed_files)
        logger.info("Stage 2 change_detector: %d symbol change(s)", len(changes))

        if not changes:
            report = build_report(pr=settings.pr_number, commit=settings.head_sha, verdicts=[])
            write_json(report, REPORT_FILENAME)
            _handle_clean_comment(gh, settings, report, warnings)
            _write_step_summary(
                build_summary(report, notice="No doc-relevant changes.", warnings=warnings or None)
            )
            _write_outputs(0, 0, REPORT_FILENAME)
            return 0

        sections = parse_docs(settings.docs_path)
        logger.info("Stage 3 doc_parser: %d doc section(s)", len(sections))

        suspects = find_suspects(changes, sections)
        logger.info("Stage 4 matcher: %d suspect section(s)", len(suspects))

        if not suspects:
            report = build_report(pr=settings.pr_number, commit=settings.head_sha, verdicts=[])
            write_json(report, REPORT_FILENAME)
            _handle_clean_comment(gh, settings, report, warnings)
            _write_step_summary(
                build_summary(report, notice="No doc-relevant changes.", warnings=warnings or None)
            )
            _write_outputs(0, 0, REPORT_FILENAME)
            return 0

        if llm is None:
            assert settings.groq_api_key is not None
            llm = GroqClient(api_key=settings.groq_api_key, model=settings.model)

        verdicts = verify(suspects, llm, settings)
        logger.info("Stage 5 verifier: %d verdict(s)", len(verdicts))

        report = build_report(pr=settings.pr_number, commit=settings.head_sha, verdicts=verdicts)
        write_json(report, REPORT_FILENAME)

        section_texts = {
            (v.section.file, v.section.start_line, v.section.end_line): v.section.text
            for v in verdicts
        }

        if report.stale > 0:
            if gh is not None and settings.pr_number > 0:
                try:
                    comment_body = build_comment(
                        report,
                        repository=settings.github_repository,
                        server_url=settings.server_url,
                        run_id=settings.run_id,
                        section_texts=section_texts,
                    )
                    gh.upsert_comment(settings.pr_number, comment_body)
                    changed_doc_lines = get_changed_doc_lines(settings.base_sha, settings.head_sha)
                    suggestions = build_suggestions(verdicts, changed_doc_lines)
                    if suggestions:
                        gh.post_suggestions(settings.pr_number, suggestions)
                except Exception as exc:
                    msg = f"Failed to post PR comment: {exc}"
                    logger.warning(msg)
                    warnings.append(msg)
        else:
            _handle_clean_comment(gh, settings, report, warnings)

        _write_step_summary(build_summary(report, warnings=warnings or None))
        _write_outputs(report.stale, report.checked, REPORT_FILENAME)

        if settings.fail_on_stale and report.stale > 0:
            return 1
        return 0

    except Exception as exc:
        safe_err = redact_secret(str(exc), settings.groq_api_key)
        msg = f"DocStale encountered a non-fatal error: {safe_err}"
        logger.warning(msg)
        warnings.append(msg)
        report = build_report(pr=settings.pr_number, commit=settings.head_sha, verdicts=[])
        write_json(report, REPORT_FILENAME)
        _write_step_summary(build_summary(report, notice=msg, warnings=warnings))
        _write_outputs(0, 0, REPORT_FILENAME)
        return 0


def run() -> int:
    """Load settings from environment and execute the DocStale pipeline."""
    try:
        settings = load_settings()
    except Exception as exc:
        msg = f"DocStale failed to load settings: {exc}"
        logger.warning(msg)
        report = build_report(pr=0, commit="", verdicts=[])
        write_json(report, REPORT_FILENAME)
        _write_step_summary(build_summary(report, notice=msg, warnings=[msg]))
        _write_outputs(0, 0, REPORT_FILENAME)
        return 0
    return run_pipeline(settings)


if __name__ == "__main__":
    sys.exit(run())
