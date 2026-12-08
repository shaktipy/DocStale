"""Markdown documentation parser that splits files into heading-based sections."""

import re
from pathlib import Path

from markdown_it import MarkdownIt

from docstale.models import DocSection

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*")
_BARE_IDENT_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)(\s*\()?")
_CAMEL_RE = re.compile(r"[a-z][A-Z]")

_MD = MarkdownIt("commonmark")


def _resolve_markdown_files(paths: list[str]) -> list[Path]:
    resolved: list[Path] = []
    seen: set[Path] = set()
    for raw in paths:
        target = Path(raw)
        if not target.exists():
            continue
        if target.is_file() and target.suffix.lower() == ".md":
            norm = target.resolve()
            if norm not in seen:
                seen.add(norm)
                resolved.append(target)
        elif target.is_dir():
            for md_file in sorted(target.rglob("*.md")):
                norm = md_file.resolve()
                if norm not in seen:
                    seen.add(norm)
                    resolved.append(md_file)
    return resolved


def _extract_code_refs(text: str) -> list[str]:
    refs: list[str] = []
    seen: set[str] = set()

    def _add(token: str) -> None:
        if token and token not in seen:
            seen.add(token)
            refs.append(token)

    def _add_identifiers(snippet: str) -> None:
        _add(snippet.strip())
        for ident in _IDENT_RE.findall(snippet):
            _add(ident)
            if "." in ident:
                _add(ident.split(".")[-1])

    def _add_bare_prose_identifiers(prose: str) -> None:
        for match in _BARE_IDENT_RE.finditer(prose):
            ident = match.group(1)
            has_call = match.group(2) is not None
            if "_" in ident or _CAMEL_RE.search(ident) or has_call:
                _add(ident)
                if "." in ident:
                    _add(ident.split(".")[-1])

    tokens = _MD.parse(text)
    for tok in tokens:
        if tok.type in {"fence", "code_block"}:
            _add_identifiers(tok.content)
        elif tok.children:
            for child in tok.children:
                if child.type == "code_inline":
                    _add_identifiers(child.content)
                elif child.type == "text":
                    _add_bare_prose_identifiers(child.content)

    return refs


def _parse_file_sections(file_path: Path) -> list[DocSection]:
    raw_text = file_path.read_text(encoding="utf-8", errors="replace")
    lines = raw_text.splitlines()
    if not lines:
        return []

    display_path = file_path.as_posix()
    headings: list[tuple[int, int, str]] = []
    in_fence = False
    fence_char = ""
    fence_len = 0

    for idx, line in enumerate(lines, start=1):
        fence_match = _FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
            continue

        if in_fence:
            continue

        heading_match = _HEADING_RE.match(line)
        if heading_match:
            level = len(heading_match.group(1))
            title = heading_match.group(2).strip()
            headings.append((idx, level, title))

    if not headings:
        text = "\n".join(lines)
        return [
            DocSection(
                file=display_path,
                heading_path=[file_path.name],
                start_line=1,
                end_line=len(lines),
                text=text,
                code_refs=_extract_code_refs(text),
            )
        ]

    sections: list[DocSection] = []
    stack: list[tuple[int, str]] = []

    for i, (start_line, level, title) in enumerate(headings):
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))
        heading_path = [item[1] for item in stack]

        end_line = headings[i + 1][0] - 1 if i + 1 < len(headings) else len(lines)
        section_text = "\n".join(lines[start_line - 1 : end_line])

        sections.append(
            DocSection(
                file=display_path,
                heading_path=heading_path,
                start_line=start_line,
                end_line=end_line,
                text=section_text,
                code_refs=_extract_code_refs(section_text),
            )
        )

    return sections


def parse_docs(paths: list[str]) -> list[DocSection]:
    """Parse Markdown files from the given file/directory paths into DocSection records."""
    sections: list[DocSection] = []
    for md_file in _resolve_markdown_files(paths):
        sections.extend(_parse_file_sections(md_file))
    return sections
