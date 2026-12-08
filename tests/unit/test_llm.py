"""Unit tests for docstale.llm."""

from types import SimpleNamespace

import pytest

from docstale.llm import GeminiClient, redact_secret


def test_redact_secret() -> None:
    assert redact_secret("Error with key AIza-12345 failed", "AIza-12345") == (
        "Error with key [REDACTED] failed"
    )
    assert redact_secret("Normal error", None) == "Normal error"


def test_gemini_client_complete_json_and_secret_redaction() -> None:
    class FakeModels:
        def generate_content(self, **kwargs):
            return SimpleNamespace(text='{"stale": false, "reason": "ok", "suggested_fix": null}')

    fake_genai = SimpleNamespace(models=FakeModels())
    client = GeminiClient(api_key="AIza-secret", model="gemini-2.5-flash", client=fake_genai)
    out = client.complete_json("sys", "usr")
    assert '"stale": false' in out

    class FailingModels:
        def generate_content(self, **kwargs):
            raise RuntimeError("bad key AIza-secret")

    failing_client = GeminiClient(
        api_key="AIza-secret",
        model="gemini-2.5-flash",
        client=SimpleNamespace(models=FailingModels()),
    )
    with pytest.raises(RuntimeError, match=r"\[REDACTED\]"):
        failing_client.complete_json("sys", "usr")
