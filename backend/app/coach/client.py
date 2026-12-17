"""LLM clients for the grounded coach (docs/06 §3, docs/13).

OpenRouter is the default provider. It exposes an OpenAI-compatible Chat
Completions API, so a small httpx client is enough and no extra SDK is needed.
An Anthropic SDK client is kept for backwards compatibility.
"""

from __future__ import annotations

import logging
from typing import Any, Protocol

import httpx

from app.core.config import settings
from app.core.errors import LLMUnavailable

logger = logging.getLogger(__name__)

MAX_TOKENS = 400
TEMPERATURE = 0.1
TIMEOUT_S = 20.0
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


class LLMClient(Protocol):
    provider: str
    model: str

    def complete(self, system: str, user: str) -> str: ...


class OpenRouterClient:
    """OpenAI-compatible client for https://openrouter.ai."""

    provider = "openrouter"

    def __init__(
        self,
        *,
        api_key: str,
        model: str | None = None,
        base_url: str = OPENROUTER_BASE_URL,
        site_url: str | None = None,
        app_name: str = "chess-helper",
        max_tokens: int = MAX_TOKENS,
        temperature: float = TEMPERATURE,
        timeout: float = TIMEOUT_S,
    ) -> None:
        self.api_key = api_key
        self.model = model or settings.coach_model
        self.base_url = base_url.rstrip("/")
        self.site_url = site_url
        self.app_name = app_name
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.timeout = timeout
        if "/" not in self.model:
            logger.warning(
                "OpenRouter model %r has no provider prefix; expected a slug like "
                "'anthropic/claude-haiku-5.5'",
                self.model,
            )

    def complete(self, system: str, user: str) -> str:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "X-OpenRouter-Title": self.app_name,
        }
        if self.site_url:
            headers["HTTP-Referer"] = self.site_url
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "response_format": {"type": "json_object"},
        }
        try:
            response = httpx.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=self.timeout,
            )
        except httpx.HTTPError as exc:
            raise LLMUnavailable(f"OpenRouter request failed: {exc}") from exc

        if response.status_code >= 400:
            detail = response.text.strip().replace("\n", " ")[:200]
            raise LLMUnavailable(
                f"OpenRouter returned {response.status_code}: {detail or 'no body'}"
            )

        try:
            body = response.json()
        except ValueError as exc:
            raise LLMUnavailable("OpenRouter returned invalid JSON") from exc

        content = _chat_content(body)
        if not content.strip():
            raise LLMUnavailable("OpenRouter returned empty content")
        return content


class AnthropicClient:
    provider = "anthropic"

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
                model=_anthropic_model(self.model),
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
    if settings.openrouter_api_key:
        return OpenRouterClient(
            api_key=settings.openrouter_api_key,
            model=settings.coach_model,
            base_url=settings.openrouter_base_url,
            site_url=settings.openrouter_site_url,
            app_name=settings.openrouter_app_name,
        )
    if settings.anthropic_api_key:
        return AnthropicClient(api_key=settings.anthropic_api_key, model=settings.coach_model)
    return None


def _chat_content(body: Any) -> str:
    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMUnavailable("OpenRouter response is missing message content") from exc
    if not isinstance(content, str):
        raise LLMUnavailable("OpenRouter response content is not text")
    return content


def _anthropic_model(model: str) -> str:
    """Accept OpenRouter slugs while still supporting the direct Anthropic SDK."""

    return model.removeprefix("anthropic/")


__all__ = ["AnthropicClient", "LLMClient", "OpenRouterClient", "default_client"]
