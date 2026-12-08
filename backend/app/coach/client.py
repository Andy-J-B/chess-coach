"""Minimal LLM client interface (docs/06 §3)."""

from __future__ import annotations

import logging
from typing import Protocol

from app.core.config import settings
from app.core.errors import LLMUnavailable

logger = logging.getLogger(__name__)

MAX_TOKENS = 400
TEMPERATURE = 0.1
TIMEOUT_S = 20.0


class LLMClient(Protocol):
    def complete(self, system: str, user: str) -> str: ...


class AnthropicClient:
    def __init__(
        self,
        *,
        api_key: str,
        model: str | None = None,
        max_tokens: int = MAX_TOKENS,
        temperature: float = TEMPERATURE,
        timeout: float = TIMEOUT_S,
    ) -> None:
        self.api_key = api_key
        self.model = model or settings.coach_model
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.timeout = timeout

    def complete(self, system: str, user: str) -> str:
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover - dependency is declared
            raise LLMUnavailable("anthropic SDK is not installed") from exc
        client = anthropic.Anthropic(api_key=self.api_key, timeout=self.timeout)
        try:
            message = client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
        except Exception as exc:
            raise LLMUnavailable(f"coach request failed: {exc}") from exc
        texts: list[str] = []
        for block in message.content:
            value = getattr(block, "text", None)
            if isinstance(value, str):
                texts.append(value)
        return "".join(texts)


def default_client() -> LLMClient | None:
    key = settings.anthropic_api_key
    if not key:
        return None
    return AnthropicClient(api_key=key, model=settings.coach_model)


__all__ = ["AnthropicClient", "LLMClient", "default_client"]
