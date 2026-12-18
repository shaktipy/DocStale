"""LLM client protocol and Groq SDK implementation."""

import logging
import time
from typing import Any, Protocol

from groq import APIConnectionError, APIError, APIStatusError, APITimeoutError, Groq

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


class GroqClient:
    """Thin wrapper over the Groq Python SDK with timeout and single retry."""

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
        self._client = client or Groq(api_key=api_key, timeout=timeout)

    def complete_json(self, system: str, user: str) -> str:
        """Call Groq chat completions at temperature 0 with 1 retry on transient failure."""
        last_exc: Exception | None = None
        for attempt in range(2):
            try:
                response = self._client.chat.completions.create(
                    model=self._model,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    temperature=0.0,
                    max_tokens=self._max_tokens,
                    response_format={"type": "json_object"},
                )
                content = response.choices[0].message.content if response.choices else ""
                return (content or "").strip()
            except (APITimeoutError, APIConnectionError, APIStatusError, APIError) as exc:
                last_exc = exc
                status_code = getattr(exc, "status_code", None)
                is_retryable = (
                    isinstance(exc, (APITimeoutError, APIConnectionError))
                    or status_code == 429
                    or (isinstance(status_code, int) and status_code >= 500)
                )
                if attempt == 0 and is_retryable:
                    logger.warning(
                        "Groq transient error (%s), retrying once...", type(exc).__name__
                    )
                    time.sleep(1.0)
                    continue
                break
            except Exception as exc:
                sanitized = redact_secret(str(exc), self._api_key)
                raise RuntimeError(f"Groq API error: {sanitized}") from exc

        sanitized = redact_secret(str(last_exc), self._api_key)
        raise RuntimeError(f"Groq API error after retry: {sanitized}") from last_exc
