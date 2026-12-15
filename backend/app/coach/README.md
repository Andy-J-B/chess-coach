# Grounded coach

`docs/06` owns this module. The LLM only rephrases facts that already exist in
the database; it never supplies moves, evaluations or tactics.

## Pipeline

1. `facts.py` builds a frozen `MoveFacts` / `ProfileFacts` from stored analysis.
   All SAN conversion happens here and `allowed_san_tokens` is the whitelist for
   validation.
2. `prompts.py` renders a versioned system prompt (`PROMPT_VERSION`) plus the
   facts JSON as the user message.
3. `client.py` wraps OpenRouter's OpenAI-compatible Chat Completions API (and
   keeps an Anthropic SDK fallback). With no `OPENROUTER_API_KEY` (and no
   `ANTHROPIC_API_KEY`), `default_client()` returns `None` and the service skips
   the provider.
4. `validator.py` rejects schema errors, SAN tokens outside the facts,
   percentages/evaluations that disagree with stored numbers, invented motifs,
   and unknown `drill_tag` values.
5. `templates.py` produces deterministic fallback text with the same facts.
6. `service.py` caches by `sha256(facts + prompt_version + provider:model)`,
   retries an invalid LLM answer once, persists the result with `provider` and
   `model` (plus raw text for audit), and enforces a per-user hourly call limit.
   Template results are cached under the model name `template`, so adding an API
   key later does not return stale fallback text.

## Facts

- Move evaluations are converted from stored White POV to the mover's POV.
- `best_line_san` comes from `best_pv_uci`; `refutation_line_san` comes from the
  cached `position_evals` row for `fen_after` when available.
- `material_balance_*` is in pawn units from the user's POV.
- `win_pct_*` and `win_loss` are already mover POV.
- Profile facts include the weakness list, skill scores, window size and up to
  three example positions per top weakness.

## Validation rules

- SAN regex covering pieces, pawn captures, castling and promotions; tokens are
  normalised by dropping `+`/`#`.
- Percentages must be within 1.5 points of `win_pct_before`, `win_pct_after` or
  `win_loss`.
- Numbers in `cp` / `centipawns` / `pawns` must match a fact within 0.1, using
  the move evals or material balances.
- Motif words (fork, pin, skewer, back rank, discovered, mate) must be backed by
  a tag or a mating SAN line.
- `drill_tag` must be one of the move's tags.

## Failure behaviour

- No key → template, `used_fallback=true`, `validated=true`.
- Provider error or invalid output after one retry → template,
  `used_fallback=true`, `validated=false`.
- Rate limit → template (the page keeps working) and a template cache entry.
- Only user moves classified inaccuracy/mistake/blunder are explainable; other
  moves raise `ValidationFailed`.

## Limitations

- OpenRouter requests JSON mode (`response_format={"type": "json_object"}`); the
  Anthropic compatibility client still relies on the prompt and a strict
  Pydantic parse.
- The rate limiter is in-process, matching the sync limiter used elsewhere in
  the MVP; a multi-worker deployment would need shared state.
- Profile validation is lighter than move validation: it checks schema, priority
  count, SAN and motif words, but not numeric claims.
- The optional `scripts/eval_coach.py` manual evaluation harness is not included.
