"""LLM client protocol and Google Gemini SDK implementation."""

import logging
import time
from typing import Any, Protocol

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

logger = logging.getLogger(__name__)


class LLMClient(Protocol):
    """Protocol for structured JSON completion clients."""

    def complete_json(self, system: str, user: str) -> str:
        """Send system and user prompts and return raw JSON text."""
        ...


def redact_secret(text: str, secret: str | None) -> str:
    """Remove any occurrence of the API key from error messages or logs."""
    if secret and secret in text:
        return text.replace(secret, "[REDACTED]")
    return text


class GeminiClient:
    """Thin wrapper over the Google GenAI Python SDK with timeout and single retry."""

    def __init__(
        self,
        api_key: str,
        model: str,
        timeout: float = 30.0,
        max_tokens: int = 1024,
        client: Any | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._max_tokens = max_tokens
        self._client = client or genai.Client(
            api_key=api_key,
            http_options=genai_types.HttpOptions(timeout=int(timeout * 1000)),
        )

    def complete_json(self, system: str, user: str) -> str:
        """Call Gemini generate_content at temperature 0 with 1 retry on transient failure."""
        config = genai_types.GenerateContentConfig(
            system_instruction=system,
            temperature=0.0,
            max_output_tokens=self._max_tokens,
            response_mime_type="application/json",
        )
        last_exc: Exception | None = None
        for attempt in range(2):
            try:
                response = self._client.models.generate_content(
                    model=self._model,
                    contents=user,
                    config=config,
                )
                return (response.text or "").strip()
            except (genai_errors.APIError, TimeoutError, ConnectionError) as exc:
                last_exc = exc
                is_retryable = not isinstance(exc, genai_errors.ClientError) or exc.code == 429
                if attempt == 0 and is_retryable:
                    logger.warning(
                        "Gemini transient error (%s), retrying once...", type(exc).__name__
                    )
                    time.sleep(1.0)
                    continue
                break
            except Exception as exc:
                sanitized = redact_secret(str(exc), self._api_key)
                raise RuntimeError(f"Gemini API error: {sanitized}") from exc

        sanitized = redact_secret(str(last_exc), self._api_key)
        raise RuntimeError(f"Gemini API error after retry: {sanitized}") from last_exc
