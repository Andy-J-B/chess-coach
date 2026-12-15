# 06 — Grounded AI Coach Explainer

**Depends on:** 00, 02 (evals, SAN helpers), 03 (tags, weakness profile), 04 (skills, for summary report)
**Owns:** `backend/app/coach/`

## Goal
Generate natural-language explanations of mistakes and overall weaknesses that are **strictly anchored** to engine-verified facts. The LLM never invents moves, evaluations or tactics. If validation fails, fall back to a templated explanation. The product must work (with plainer text) with no LLM key configured.

## Two explanation types
1. **Move explanation** (`subject_type="move"`): why the user's move was weak, what the engine prefers, what tactic/idea was missed.
2. **Profile summary** (`subject_type="profile"`): 3–5 short paragraphs on top weaknesses and what to practice, based on `WeaknessItem`s and `SkillDimensionScore`s.

## Step 1 — Facts builder (`facts.py`, deterministic)
```python
class MoveFacts(BaseModel):
    fen_before: str
    side_to_move: Literal["white","black"]
    move_number: int
    played_san: str
    best_san: str
    played_classification: str
    eval_before_user_pov_cp: int | None; eval_before_mate: int | None
    eval_after_user_pov_cp: int | None;  eval_after_mate: int | None
    win_pct_before: float; win_pct_after: float; win_loss: float
    best_line_san: list[str]                # ≤ 6 plies, from engine PV, converted with pv_to_san
    refutation_line_san: list[str]          # opponent best reply line after played move, ≤ 6 plies
    phase: str
    tags: list[{tag, role, details}]        # verbatim from move_tags
    time_spent_ms: int | None; clock_ms_after: int | None; in_time_trouble: bool
    material_balance_before: int; material_balance_after_best_line: int | None
    allowed_san_tokens: list[str]           # every SAN token appearing in the fact lists above (for validation)

class ProfileFacts(BaseModel):
    top_weaknesses: list[WeaknessItem]; skills: list[SkillDimensionScore]; window_games: int
    example_positions: list[{move_id, fen_before, played_san, best_san, tag}]  # ≤ 3 per weakness
```
All SAN conversion happens here. Build `allowed_san_tokens` as the set of SAN moves present anywhere in the facts.

## Step 2 — Prompting (`prompts.py`, versioned)
- `PROMPT_VERSION = "v1"`; store in cache key.
- System prompt rules (put verbatim into the file):
  - You are a chess coach. Use ONLY the facts JSON. Never suggest a move or evaluation that is not in `facts`.
  - Do not state centipawn numbers unless present; prefer win-probability phrasing ("dropped your winning chances from 62% to 31%").
  - If `tags` are empty, say the main issue is a general positional/accuracy slip and do not invent a tactic.
  - Refer to moves in SAN exactly as given. No variations beyond `best_line_san` / `refutation_line_san`.
  - Output JSON: `{"headline": str (≤ 12 words), "what_happened": str, "what_was_better": str, "lesson": str, "drill_tag": str|null}`; each text field ≤ 2 sentences.
- Few-shot examples (2–3 hand-written, facts → output).
- Profile prompt analogous, with output `{"summary": str, "priorities": [{"title": str, "why": str, "practice": str}]}` (≤ 3 priorities).

## Step 3 — LLM client (`client.py`)
OpenRouter's OpenAI-compatible Chat Completions API; model from `COACH_MODEL`
as an OpenRouter slug (for example `anthropic/claude-haiku-5.5`); temperature
0–0.2; max tokens ~400; request JSON output with `response_format`; timeout
20 s; 1 retry on invalid JSON. If `OPENROUTER_API_KEY` is missing, fall back to
`ANTHROPIC_API_KEY` for backwards compatibility; if neither key is set, skip
straight to the template fallback.

## Step 4 — Output validator (`validator.py`, deterministic)
Reject (and retry once, then fall back) when:
- Output fails schema.
- Any SAN-looking token (regex for SAN incl. castling) in any text field is not in `allowed_san_tokens`.
- Any percentage in the text differs from `win_pct_before/after/win_loss` by more than 1.5 points (extract `\d+(\.\d+)?%`).
- Any centipawn/pawn-unit number appears that isn't derivable from facts (simple rule: reject digits followed by "cp", "centipawn", or "pawns" unless value matches ±0.1 of facts).
- Mentions a motif keyword (fork, pin, skewer, back rank, discovered, mate) not present in `facts.tags` or `best_line_san` implied mate (SAN ends with `#`).
Return structured list of violations for logging/tests.

## Step 5 — Template fallback (`templates.py`)
Deterministic sentences from facts: e.g. "{played_san} dropped your winning chances from {before}% to {after}%. The engine preferred {best_san} ({best_line_san[:3]}). Detected: {tag labels}." One template per tag, plus generic. Mark `used_fallback=true`.

## Step 6 — Service & caching (`service.py`)
```python
def explain_move(session, move_id: int) -> CoachExplanation
def explain_profile(session, user_id: int, scope: str = "all") -> CoachExplanation
```
- `cache_key = sha256(canonical_json(facts) + prompt_version + provider:model)`. Look up `coach_explanations` first.
- Persist `validated`, `used_fallback`, raw LLM text (for audit).
- Only explain user moves classified `inaccuracy+` (return 404-style error otherwise).
- Rate-limit guard: max N LLM calls per user per hour (config).

## Safety/quality
- Never send PGN of the opponent's identity/PII beyond what's in facts (facts contain only FEN/SAN/numbers/tags).
- Log violations to a metric counter for later prompt tuning.

## Acceptance criteria
- Given a fixture `MoveFacts`, a stubbed LLM that returns an output containing a move not in facts is **rejected and fallback used**.
- A stubbed valid output passes and is cached; second call makes zero LLM calls.
- With no API key, endpoint still returns a coherent templated explanation.
- Unit tests for the validator cover each violation rule (≥ 3 cases each).
- Prompt snapshot test: building the prompt for a fixture produces stable text.

## Tests
- Unit: facts builder (from stored analyzed rows → expected SAN lines).
- Unit: validator rules, templates.
- Integration: service with a fake LLM client (injectable interface `LLMClient.complete(system, user) -> str`).
- Optional manual eval script `scripts/eval_coach.py` that runs 20 fixture positions against the real model and reports validator pass-rate.
