"""Unit tests for docstale.llm."""

from types import SimpleNamespace

import pytest

from docstale.llm import GroqClient, redact_secret


def test_redact_secret() -> None:
    assert redact_secret("Error with key gsk-12345 failed", "gsk-12345") == (
        "Error with key [REDACTED] failed"
    )
    assert redact_secret("Normal error", None) == "Normal error"


def test_groq_client_complete_json_and_secret_redaction() -> None:
    class FakeCompletions:
        def create(self, **kwargs):
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content='{"stale": false, "reason": "ok", "suggested_fix": null}'
                        )
                    )
                ]
            )

    fake_groq = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))
    client = GroqClient(api_key="gsk-secret", model="openai/gpt-oss-120b", client=fake_groq)
    out = client.complete_json("sys", "usr")
    assert '"stale": false' in out

    class FailingCompletions:
        def create(self, **kwargs):
            raise RuntimeError("bad key gsk-secret")

    failing_client = GroqClient(
        api_key="gsk-secret",
        model="openai/gpt-oss-120b",
        client=SimpleNamespace(chat=SimpleNamespace(completions=FailingCompletions())),
    )
    with pytest.raises(RuntimeError, match=r"\[REDACTED\]"):
        failing_client.complete_json("sys", "usr")
