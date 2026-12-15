# Plan 06 — Grounded AI coach explainer — DONE

**Status:** complete. `app/coach/` builds deterministic facts, prompts a swappable
LLM client, strictly validates the response against those facts, falls back to
templates when no key or invalid output is available, and caches results.
`/api/moves/{id}/explanation` and `/api/users/{username}/summary` now use it.

## What was built

### Facts (`facts.py`)
- `MoveFacts` carries only stored/derived data: FEN, mover POV evals, win%,
  played/best SAN, best and refutation SAN lines, tags, clock/trouble flags,
  material balances and `allowed_san_tokens`.
- `ProfileFacts` carries the weakness list, persisted skill scores, window size
  and up to three example positions per top weakness.
- Refutation lines are read from the cached `position_evals` row for `fen_after`;
  no engine call is made during explanation.
- All SAN conversion and White-to-mover POV conversion happens here.

### Prompts (`prompts.py`)
- `PROMPT_VERSION = "v1"`; system prompts contain the docs/06 rules verbatim and
  two hand-written facts→output examples.
- Prompt snapshot fixture: `tests/fixtures/coach_move_prompt.txt`.

### LLM client (`client.py`)
- `LLMClient.complete(system, user) -> str` protocol for injection in tests.
- `OpenRouterClient` posts to OpenRouter's OpenAI-compatible chat endpoint with
  JSON mode, `COACH_MODEL` (OpenRouter slug), temperature 0.1, 400 max tokens and
  a 20 s timeout. `default_client()` returns `None` when no key is configured.
- `AnthropicClient` remains available for backwards compatibility when only
  `ANTHROPIC_API_KEY` is set.

### Validation (`validator.py`)
- Strict Pydantic parsing with extra fields forbidden.
- Rejects SAN tokens outside the facts, percentages >1.5 points off stored win%
  values, cp/pawn numbers that do not match eval or material facts, invented
  motifs (fork/pin/skewer/back rank/discovered/mate), and unknown `drill_tag`s.
- Profile text additionally checks ≤3 priorities and SAN/motif grounding.

### Fallback (`templates.py`)
- Deterministic move/profile sentences using the same facts, with a lesson per
  tag and a generic positional lesson when no tag exists.
- `used_fallback=true` is surfaced through the API.

### Service & caching (`service.py`)
- Cache key is `sha256(facts + prompt_version + provider:model)`; stored in
  `coach_explanations` with provider, model, raw text, validation flag and
  fallback flag.
- One retry on invalid JSON/output, then template fallback.
- Template fallback is cached under model `template`, so adding a key later
  produces real LLM text instead of a stale fallback.
- In-process per-user hourly limiter (`COACH_MAX_CALLS_PER_HOUR`, default 30).
- Only user moves classified inaccuracy/mistake/blunder are explainable.

### API wiring
- Added `app/coach/explainer.py` shim because the existing routers import that
  path; it re-exports `explain_move` / `explain_profile`.
- No schema changes, so the OpenAPI snapshot is unchanged.

## Tests / fixtures
- `tests/unit/test_coach_facts.py` — POV conversion, SAN lines, refutation,
  material replay, missing win% fallback, illegal best move, tag details.
- `tests/unit/test_coach_validator.py` — valid output, SAN/percentage/cp/motif
  violations (3+ cases per rule), mate allowance, schema rejection, profile
  rules.
- `tests/unit/test_coach_prompts.py` — prompt snapshot, template facts,
  generic/time-trouble lessons, profile priority cap.
- `tests/unit/test_coach_client.py` — OpenRouter request shape, JSON mode,
  custom base URL, HTTP/network/malformed-response fallbacks, provider-aware
  cache key and factory selection.
- `tests/integration/test_coach_service.py` — valid LLM output cached after one
  call, provider-separated cache entries, invalid output retried twice then
  fallback, no-key template path, non-explainable rejection, profile
  LLM/fallback, template cache model, rate-limiter window.
- Full suite: `251 passed, 4 deselected`; ruff/format/mypy (now including
  `app/coach`) clean.

## Things to note / limitations
- OpenRouter requests native JSON mode; the Anthropic compatibility path relies
  on the prompt plus strict Pydantic parsing and one retry.
- The hourly limiter is in-process, like the sync limiter; multi-worker
  deployments need shared state.
- Profile validation does not enforce numeric claims (weakness rates) as
  strictly as move validation enforces win%/evals.
- Refutation lines are empty when `fen_after` has no cached `position_evals`
  row; the prompt/templates still work.
- The optional manual `scripts/eval_coach.py` harness from docs/06 was not
  added.

## Further features / ideas
- Add native JSON/tool output where the provider supports it and keep the same
  validator as the safety net.
- Add `scripts/eval_coach.py` running 20 fixture positions against the real
  model and reporting validator pass-rate.
- Share the rate limiter through Redis/Postgres when the app runs multiple
  workers.
- Add a “why this score” mode that turns the scoring components into facts for
  the profile summary.
- Cache only the validated LLM text and invalidate by prompt version; currently
  the full facts JSON is stored for audit.
- Localise template strings and expose the prompt version in the API for A/B
  testing.
