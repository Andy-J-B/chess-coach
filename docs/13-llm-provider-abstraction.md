# 13 — Configurable LLM Providers (Anthropic, Gemini, OpenAI-compatible)

**Depends on:** 00, 06 (coach explainer)
**Owns:** `backend/app/coach/client.py`, new `backend/app/coach/providers/`,
config, coach cache key and provider metadata

**Status:** planned. Nothing in this plan is implemented yet.

## Goal

Allow the coach to use Gemini, OpenAI, an OpenAI-compatible endpoint, or
Anthropic without changing the coach facts, prompts, validator, templates or
frontend. The hard rule stays the same:

> The LLM only rewrites verified facts. It never produces moves, evaluations,
> tags or scores.

## Current state

- `app/coach/client.py` defines `LLMClient.complete(system, user) -> str` and a
  single `AnthropicClient`.
- `default_client()` reads `ANTHROPIC_API_KEY` and `COACH_MODEL`; an empty key
  returns `None` and the service uses the template fallback.
- `app/coach/service.py` calls `default_client()`, builds facts/prompts, parses
  JSON, validates it, retries once on invalid output, then falls back.
- The cache key is `sha256(facts + PROMPT_VERSION + model)`. It does not include
  a provider, so the same model name on two providers could collide.
- `coach_explanations` stores `model` but not `provider`.

## Design: provider adapters behind the existing protocol

Keep the protocol unchanged:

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
# New canonical settings
LLM_PROVIDER=anthropic          # anthropic|openai|openai_compatible|google|none
LLM_API_KEY=
LLM_MODEL=
LLM_BASE_URL=                   # only for openai_compatible (and optional for openai)
LLM_MAX_TOKENS=400
LLM_TEMPERATURE=0.1
LLM_TIMEOUT_S=20

# Backwards compatible aliases
ANTHROPIC_API_KEY=              # used when LLM_PROVIDER=anthropic and LLM_API_KEY is empty
COACH_MODEL=claude-3-5-sonnet-latest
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

- Define `provider_identity = f"{provider}:{model}"`.
- `cache_key = sha256(canonical_facts + PROMPT_VERSION + provider_identity)`.
- Add `coach_explanations.provider` (migration `0005_coach_provider.py`) and
  backfill existing rows with `anthropic` (or `legacy` when unknown).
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
