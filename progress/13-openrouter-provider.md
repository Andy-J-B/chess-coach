# Plan 13 (partial) — OpenRouter coach provider — DONE

**Status:** OpenRouter is implemented and is the default coach provider, and
`coach_explanations.provider` is persisted with a backfill. The rest of plan 13
(a `providers/` package, Gemini/OpenAI adapters and `LLM_PROVIDER`) remains
planned.

## What changed

- `app/coach/client.py`
  - Added `OpenRouterClient` for OpenRouter's OpenAI-compatible
    `POST /api/v1/chat/completions` endpoint using the existing `httpx`
    dependency.
  - Sends `response_format={"type": "json_object"}`, temperature 0.1, 400 max
    tokens and a 20 s timeout.
  - Supports `OPENROUTER_BASE_URL`, optional `OPENROUTER_SITE_URL` and
    `OPENROUTER_APP_NAME` attribution headers.
  - Translates HTTP, network, malformed-JSON and missing-content failures into
    `LLMUnavailable`, so the existing template fallback still works.
  - `default_client()` prefers `OPENROUTER_API_KEY`, then falls back to
    `ANTHROPIC_API_KEY`, then `None`.
  - The Anthropic client accepts OpenRouter-style `anthropic/...` slugs by
    stripping the prefix for the direct SDK.
- `app/core/config.py`
  - Added the OpenRouter settings.
  - `COACH_MODEL` now defaults to `anthropic/claude-haiku-5.5` and is documented
    as an OpenRouter slug.
  - `llm_enabled` is true when either OpenRouter or Anthropic has a key.
- `app/coach/service.py`
  - Cache key is now `sha256(facts + PROMPT_VERSION + provider:model)`.
  - Template fallback keys use the `template:template` identity.
  - `_store()` persists `provider` next to `model`.
- `app/db/models.py` + `alembic/versions/0003_coach_provider.py`
  - Added `coach_explanations.provider` (`VARCHAR(32)`, not null).
  - Backfill: template rows → `template`, old non-template rows → `anthropic`,
    rows whose model contains `/` → `legacy` (provider cannot be proven).
- `.env.example`, docs and coach README updated for OpenRouter.

## Why this shape

The coach contract only needs `complete(system, user) -> str`. OpenRouter is
OpenAI-compatible, so a small typed `httpx` client avoids a new SDK dependency
and keeps tests deterministic with `respx`. The facts builder, prompts,
validator and templates were not changed.

## Tests

- `tests/unit/test_coach_client.py` — factory precedence, request body/headers,
  custom base URL, HTTP/network/malformed response handling, provider-aware
  cache key.
- `tests/integration/test_coach_service.py` — a second provider with the same
  model name does not reuse the first provider's cache row; stored rows carry
  the expected provider/model.
- `tests/test_migrations.py` — migration drift plus the provider backfill for
  template, Anthropic-era and unknown/newer rows.
- Existing coach unit/integration suites still pass.

## Follow-ups

- Split adapters into `app/coach/providers/` and add Gemini/OpenAI plus
  `LLM_PROVIDER`.
- Run a live OpenRouter smoke test with a real key and a representative
  OpenRouter model slug.
