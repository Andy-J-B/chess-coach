# 13 — Configurable LLM Providers (Anthropic, Gemini, OpenAI-compatible)

**Depends on:** 00, 06 (coach explainer)
**Owns:** `backend/app/coach/client.py`, new `backend/app/coach/providers/`,
config, coach cache key and provider metadata

**Status:** partially implemented. OpenRouter (OpenAI-compatible) and Anthropic
adapters live in `app/coach/client.py`, and `coach_explanations.provider` is
persisted. A `providers/` package, Gemini/OpenAI adapters and the
`LLM_PROVIDER` switch remain planned.

## Goal

Allow the coach to use Gemini, OpenAI, an OpenRouter endpoint, or Anthropic
without changing the coach facts, prompts, validator, templates or frontend. The
hard rule stays the same:

> The LLM only rewrites verified facts. It never produces moves, evaluations,
> tags or scores.

## Current state

- `app/coach/client.py` defines `LLMClient.complete(system, user) -> str` plus
  `provider`/`model` attributes, `OpenRouterClient`, `AnthropicClient` and
  `default_client()`.
- `default_client()` prefers `OPENROUTER_API_KEY`; an empty OpenRouter key falls
  back to `ANTHROPIC_API_KEY`; no key returns `None` and the service uses the
  template fallback.
- `COACH_MODEL` defaults to an OpenRouter slug
  (`anthropic/claude-haiku-5.5`). `OPENROUTER_BASE_URL`, `OPENROUTER_SITE_URL`
  and `OPENROUTER_APP_NAME` are configurable.
- `app/coach/service.py` calls `default_client()`, builds facts/prompts, parses
  JSON, validates it, retries once on invalid output, then falls back.
- The cache key is `sha256(facts + PROMPT_VERSION + provider:model)`, so the same
  model name on two providers cannot collide. `coach_explanations.provider`
  stores the audit trail alongside `model`.
- OpenRouter requests JSON mode with
  `response_format={"type": "json_object"}`. Anthropic keeps the prompt-only JSON
  contract.

## Remaining design: provider adapters behind the existing protocol

The current `client.py` is intentionally small. When more providers are needed,
split it as follows. Keep the protocol unchanged:

```python
class LLMClient(Protocol):
    def complete(self, system: str, user: str) -> str: ...
```

Add `backend/app/coach/providers/`:

| Module | Provider | Notes |
|---|---|---|
| `anthropic.py` | Anthropic | Move the current `AnthropicClient` here |
| `openai.py` | OpenAI and OpenAI-compatible | Chat Completions; `base_url` supports OpenRouter, Ollama, vLLM, LM Studio |
| `google.py` | Gemini | `generateContent` with JSON response MIME type |
| `factory.py` | — | `get_llm_client(settings) -> LLMClient | None` |

The existing `LLMClient` import path can re-export for compatibility.

### Configuration

```dotenv
# Implemented now (OpenRouter)
OPENROUTER_API_KEY=
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_SITE_URL=
OPENROUTER_APP_NAME=chess-helper
COACH_MODEL=anthropic/claude-haiku-5.5

# Backwards-compatible Anthropic fallback
ANTHROPIC_API_KEY=

# Planned canonical settings
LLM_PROVIDER=openrouter         # anthropic|openai|openai_compatible|google|none
LLM_API_KEY=
LLM_MODEL=
LLM_BASE_URL=
LLM_MAX_TOKENS=400
LLM_TEMPERATURE=0.1
LLM_TIMEOUT_S=20
```

`LLM_PROVIDER=none` (or no key) disables the LLM path and uses templates. If
`LLM_PROVIDER` is set to an unknown value, fail fast at startup rather than
silently falling back.

### Adapter requirements

- Read the key/model from `Settings`, not from module globals.
- Send the same `system` and `user` strings built by `prompts.py`.
- Request JSON output:
  - Anthropic: current messages API.
  - OpenAI: `response_format={"type": "json_object"}` when supported.
  - Gemini: `response_mime_type="application/json"`.
- Return only concatenated text. The service still parses/validates it.
- Translate SDK/HTTP errors into `LLMUnavailable` so the existing fallback path
  handles them.
- Timeouts and at most 2 attempts are owned by the service; adapters should not
  retry indefinitely.
- Never log API keys. Facts contain FEN/SAN/numbers/tags only; do not add PII.

Dependencies: add `openai` and `google-genai` as an optional `llm` extra (or
main dependencies if the product always ships provider choice). If an extra is
missing, `get_llm_client` raises `LLMUnavailable` and the coach falls back.

### Cache and audit

- `provider_identity = f"{provider}:{model}"`.
- `cache_key = sha256(canonical_facts + PROMPT_VERSION + provider_identity)`.
- `coach_explanations.provider` is implemented (migration
  `0003_coach_provider.py`). Existing rows were backfilled with `template` for
  template rows, `anthropic` for the old Anthropic client and `legacy` when the
  model looks like a newer provider slug.
- Template rows keep `model="template"` and `provider="template"`; adding a key
  later must not reuse fallback text.
- Optionally expose `provider`/`model` on `CoachExplanation` for diagnostics;
  do not expose keys.

### Prompt compatibility

- Keep one prompt version and one JSON schema. Provider differences are
  transport-level, not fact-level.
- If a provider has no system role, prepend the system text to the user prompt
  in that adapter only.
- Keep `max_tokens=400` and temperature ≤0.2.
- The validator and template fallback remain unchanged.

## Frontend

- No user-facing model picker in the MVP; this is deployment configuration.
- Keep the existing "template fallback" chip.
- Optional dev-only diagnostics: `GET /api/admin/coach/provider` returns
  `{enabled, provider, model}` for an authenticated admin; never the key.
- A future per-user coach preference can reuse the same factory, but is out of
  scope.

## Tests

- Unit: factory chooses the right adapter from settings; missing key → `None`;
  unknown provider → startup error.
- Unit: each adapter with a fake SDK/HTTP transport:
  - valid JSON text;
  - malformed response;
  - timeout/connection error → `LLMUnavailable`;
  - auth error → `LLMUnavailable`.
- Unit: cache key differs for the same model under different providers; template
  key is stable.
- Integration: service with a fake Gemini/OpenAI client produces a validated
  explanation; invalid output falls back; no-key path still returns a template.
- No live provider calls in CI.

## Acceptance criteria

- Setting `LLM_PROVIDER=google`, `LLM_API_KEY`, and `LLM_MODEL` produces grounded
  coach text with no code changes.
- The same works for OpenAI and OpenAI-compatible endpoints (including a local
  Ollama/OpenRouter base URL).
- Existing Anthropic environment variables continue to work.
- No provider can bypass the facts builder, validator or template fallback.
- Switching provider/model produces a distinct cache entry and never reuses
  another provider's text.
- `make lint` and the coach tests pass; OpenAPI/frontend types are regenerated if
  the explanation schema changes.
