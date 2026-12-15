from __future__ import annotations

import json

import httpx
import pytest
import respx
from app.coach.client import AnthropicClient, OpenRouterClient, default_client
from app.coach.facts import ProfileFacts
from app.coach.service import cache_key
from app.core.config import settings
from app.core.errors import LLMUnavailable

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


def test_default_client_prefers_openrouter(monkeypatch):
    monkeypatch.setattr(settings, "openrouter_api_key", "openrouter-key")
    monkeypatch.setattr(settings, "anthropic_api_key", "anthropic-key")

    client = default_client()

    assert isinstance(client, OpenRouterClient)
    assert client.api_key == "openrouter-key"
    assert client.model == settings.coach_model


def test_default_client_keeps_anthropic_fallback(monkeypatch):
    monkeypatch.setattr(settings, "openrouter_api_key", None)
    monkeypatch.setattr(settings, "anthropic_api_key", "anthropic-key")

    client = default_client()

    assert isinstance(client, AnthropicClient)
    assert client.api_key == "anthropic-key"


def test_default_client_without_keys_is_none(monkeypatch):
    monkeypatch.setattr(settings, "openrouter_api_key", None)
    monkeypatch.setattr(settings, "anthropic_api_key", None)

    assert default_client() is None


@respx.mock
def test_complete_sends_json_mode_and_returns_content():
    route = respx.post(OPENROUTER_URL).mock(
        return_value=httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"headline": "ok"}'}}]},
        )
    )
    client = OpenRouterClient(
        api_key="secret-key",
        model="anthropic/claude-haiku-5.5",
        site_url="https://example.com",
        app_name="chess-helper",
    )

    assert client.complete("system prompt", "user prompt") == '{"headline": "ok"}'

    request = route.calls[0].request
    assert request.headers["Authorization"] == "Bearer secret-key"
    assert request.headers["HTTP-Referer"] == "https://example.com"
    assert request.headers["X-OpenRouter-Title"] == "chess-helper"
    payload = json.loads(request.content)
    assert payload["model"] == "anthropic/claude-haiku-5.5"
    assert payload["temperature"] == 0.1
    assert payload["max_tokens"] == 400
    assert payload["response_format"] == {"type": "json_object"}
    assert payload["messages"] == [
        {"role": "system", "content": "system prompt"},
        {"role": "user", "content": "user prompt"},
    ]


@respx.mock
def test_complete_uses_custom_base_url():
    route = respx.post("https://gateway.example.com/v1/chat/completions").mock(
        return_value=httpx.Response(
            200,
            json={"choices": [{"message": {"content": "{}"}}]},
        )
    )
    client = OpenRouterClient(
        api_key="secret-key",
        model="local/model",
        base_url="https://gateway.example.com/v1/",
    )

    assert client.complete("system", "user") == "{}"
    assert route.called


@respx.mock
def test_http_error_becomes_llm_unavailable():
    respx.post(OPENROUTER_URL).mock(
        return_value=httpx.Response(401, json={"error": {"message": "invalid key"}})
    )
    client = OpenRouterClient(api_key="bad", model="anthropic/claude-haiku-5.5")

    with pytest.raises(LLMUnavailable, match="401"):
        client.complete("system", "user")


@respx.mock
def test_network_error_becomes_llm_unavailable():
    respx.post(OPENROUTER_URL).mock(side_effect=httpx.ConnectError("connection refused"))
    client = OpenRouterClient(api_key="secret", model="anthropic/claude-haiku-5.5")

    with pytest.raises(LLMUnavailable, match="OpenRouter request failed"):
        client.complete("system", "user")


@respx.mock
def test_invalid_json_body_becomes_llm_unavailable():
    respx.post(OPENROUTER_URL).mock(return_value=httpx.Response(200, text="not json"))
    client = OpenRouterClient(api_key="secret", model="anthropic/claude-haiku-5.5")

    with pytest.raises(LLMUnavailable, match="invalid JSON"):
        client.complete("system", "user")


@respx.mock
def test_missing_choices_becomes_llm_unavailable():
    respx.post(OPENROUTER_URL).mock(return_value=httpx.Response(200, json={"choices": []}))
    client = OpenRouterClient(api_key="secret", model="anthropic/claude-haiku-5.5")

    with pytest.raises(LLMUnavailable, match="missing message content"):
        client.complete("system", "user")


def test_cache_key_includes_provider():
    facts = ProfileFacts()

    assert cache_key(facts, "openrouter", "same-model") != cache_key(
        facts, "anthropic", "same-model"
    )
    assert cache_key(facts, "template", "template") == cache_key(facts, "template", "template")
