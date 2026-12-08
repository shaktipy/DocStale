"""Unit tests for docstale.verifier."""

from docstale.config import Settings
from docstale.models import DocSection, Suspect, SymbolChange
from docstale.verifier import SYSTEM_PROMPT, verify


class FakeLLM:
    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls = 0

    def complete_json(self, system: str, user: str) -> str:
        self.calls += 1
        return self._responses.pop(0)


def _make_suspect(name: str = "fn") -> Suspect:
    return Suspect(
        section=DocSection(
            file="README.md",
            heading_path=[name],
            start_line=1,
            end_line=5,
            text=f"Calls `{name}()`.",
            code_refs=[name],
        ),
        changes=[
            SymbolChange(
                file="app.py",
                symbol=name,
                kind="function",
                change_type="default",
                old_source=f"def {name}(x=1): pass",
                new_source=f"def {name}(x=2): pass",
                param_names=["x"],
            )
        ],
    )


def test_verify_strips_fences_and_retries_invalid_json() -> None:
    llm = FakeLLM(
        [
            "not valid json",
            '```json\n{"stale": true, "reason": "Default changed.", "suggested_fix": "x=2"}\n```',
        ]
    )
    verdicts = verify([_make_suspect()], llm, Settings())
    assert llm.calls == 2
    assert len(verdicts) == 1
    assert verdicts[0].status == "ok"
    assert verdicts[0].stale is True
    assert verdicts[0].suggested_fix == "x=2"


def test_verify_marks_error_after_two_invalid_responses() -> None:
    llm = FakeLLM(["bad1", "bad2"])
    verdicts = verify([_make_suspect()], llm, Settings())
    assert llm.calls == 2
    assert verdicts[0].status == "error"
    assert verdicts[0].stale is False


def test_verify_enforces_max_sections() -> None:
    llm = FakeLLM(['{"stale": false, "reason": "ok", "suggested_fix": null}'])
    suspects = [_make_suspect("a"), _make_suspect("b"), _make_suspect("c")]
    verdicts = verify(suspects, llm, Settings(max_sections=1))
    assert llm.calls == 1
    assert verdicts[0].status == "ok"
    assert verdicts[1].status == "skipped"
    assert verdicts[2].status == "skipped"
    assert "skipped" in verdicts[1].reason


def test_system_prompt_requires_complete_section_with_heading() -> None:
    assert "complete corrected section text" in SYSTEM_PROMPT
    assert "including its heading" in SYSTEM_PROMPT
