"""Pydantic v2 data models for the DocStale pipeline."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ChangedFile(BaseModel):
    """Represents a changed Python file between base and head commits."""

    path: str
    status: Literal["added", "modified", "deleted", "renamed"]
    base_source: str | None
    head_source: str | None


class SymbolChange(BaseModel):
    """Represents a meaningful API-level change to a Python symbol."""

    file: str
    symbol: str
    kind: Literal["function", "class", "constant"]
    change_type: Literal["added", "removed", "signature", "default", "decorator", "docstring"]
    old_source: str | None
    new_source: str | None
    param_names: list[str] = Field(default_factory=list)


class DocSection(BaseModel):
    """Represents a heading-delimited section of a Markdown document."""

    file: str
    heading_path: list[str]
    start_line: int
    end_line: int
    text: str
    code_refs: list[str]


class Suspect(BaseModel):
    """A documentation section paired with the code changes that reference it."""

    section: DocSection
    changes: list[SymbolChange]


class LLMVerdictResponse(BaseModel):
    """Structured JSON schema returned by the LLM verification call."""

    stale: bool
    reason: str
    suggested_fix: str | None = None


class Verdict(BaseModel):
    """Verification outcome for a single suspect documentation section."""

    section: DocSection
    changes: list[SymbolChange]
    stale: bool
    reason: str
    suggested_fix: str | None = None
    status: Literal["ok", "error", "skipped"] = "ok"


class ReportItem(BaseModel):
    """Single result item in the JSON report."""

    doc_file: str
    section: str
    lines: list[int]
    code_ref: str
    change_type: str
    stale: bool
    reason: str
    suggested_fix: str | None = None
    status: Literal["ok", "error", "skipped"] = "ok"


class Report(BaseModel):
    """Top-level report written to docstale-report.json and rendered to markdown."""

    pr: int
    commit: str
    timestamp: datetime
    checked: int
    stale: int
    skipped: int
    results: list[ReportItem]


class ReviewSuggestion(BaseModel):
    """Inline GitHub PR review suggestion comment for a stale doc section."""

    path: str
    start_line: int
    end_line: int
    body: str
