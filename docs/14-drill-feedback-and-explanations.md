# 14 — Drill Feedback and "Why This Move Is Bad"

**Depends on:** 00, 02 (engine evals), 03 (tags), 05 (scenarios), 06 (coach),
11 (auth)
**Owns:** `backend/app/scenarios/validator.py`, scenario facts/explanation
surface, `frontend/src/pages/DrillsPage.tsx`

**Status:** the multi-step feedback bug is fixed with a regression test. The
deterministic "why" facts and coach explanation are planned.

## Goal

Make drills teach, not only grade:

- The feedback must name the move the user actually got wrong.
- A wrong move should explain *why* it is wrong, using deterministic facts
  (win% loss, tags, the engine's better idea), not a generic "not best".
- The full solution must still stay hidden until the drill is solved or the user
  chooses `reveal=true`.
- The coach LLM may rewrite those facts, but must never invent a move, eval or
  tactic.

## How drills are made today

`app/scenarios/generator.py`:

1. Reads the user's top weaknesses across every category and picks candidate
   moves, interleaving them by weakness rank so opening/endgame/time/conversion
   weaknesses are not crowded out by tactical blunders. `focus_tags` or
   `focus_key` narrow generation further.
2. Builds a draft for:
   - blunders, or mistakes with `win_loss ≥ 15` → `blunder_fix`;
   - `missed_opportunity`/`missed_tactic` → `missed_tactic` or
     `recurring_motif`; missed mate → `force_mate`;
   - `failed_conversion`/`failed_to_hold` → `endgame_drill`;
   - `opening_deviation` → `opening_repair`.
3. Validates the draft with Stockfish MultiPV=3 at the analysis depth + 2:
   - accepted moves are within 3 win% of the best;
   - reject if the best move is <10 win% better than the played move;
   - reject >3 accepted moves for tactic goals;
   - reject trivial non-conversion positions beyond ±800 cp;
   - forced mate must be ≤5 moves;
   - trim the solution PV to 8 plies and replay it legally.
4. Stores `accepted_moves`, `solution_pv_uci`, theme tags, difficulty, hints,
   source game and source ply. Max 3 scenarios per game, 20 by default,
   de-duplicated by `(fen_key, scenario_type)`.

So yes: drills come from the user's own analysed games, and every solution is
engine-verified.

## What feedback does today (and the bug)

`evaluate_attempt` compares the user's moves to `solution_pv_uci` and returns a
short string:

- wrong first move: `Not best: {san} is not one of the engine's top moves.`
- later move wrong: it used to name the **first** move, not the failing move.
- it does not say how much the move lost, which tactic it allowed, or what the
  better idea was.

### Bug fix (landed)

`evaluate_attempt` now tracks the failing move together with the FEN before it.
The feedback converts that move to SAN in the correct position. A correct first
move followed by a wrong continuation now says:

```text
Not best: a3 does not follow the engine's main line. Try again.
```

instead of blaming the earlier correct move. Regression coverage is in
`backend/tests/integration/test_scenario_generator.py`
(`test_feedback_names_the_failing_continuation_not_the_correct_first_move`).

## Deterministic "why" facts

Add a `ScenarioFacts` builder next to `app/coach/facts.py` (or reuse
`MoveFacts` when the source move is still available):

```text
ScenarioFacts {
  fen_before, side_to_move, move_number,
  played_san, best_san, classification,
  eval_before_user_pov_cp, eval_after_user_pov_cp,
  win_pct_before, win_pct_after, win_loss,
  tags: [{tag, role, details}],
  best_line_san: list[str],        # ≤ 6 plies
  phase,
  time_spent_ms, in_time_trouble,
  allowed_san_tokens: list[str]    # everything present in the facts
}
```

Sources:

- `scenarios.source_game_id` + `source_ply` → the original `Move` row;
- its `move_tags`, `eval_*`, `win_*`, `classification`, `phase`;
- `GameStats` for time trouble and accuracy context;
- `best_pv_uci` from the move or the scenario's `solution_pv_uci`.

Store the facts on the scenario at generation time (`scenarios.facts JSONB`,
migration `0006_scenario_facts.py`) so feedback does not drift. Recompute and
update them when `reanalyze_game` changes the source move. Facts never contain
prose; SAN conversion happens in the builder.

## Feedback behavior

### 1. Immediate wrong move (no solution leak)

- Show the SAN of the actual failing move.
- If the move is the first move and the engine/cache has a score for the result,
  show a bounded loss: "That drops your winning chances by about 18 points."
  Compute with `win_pct_from_score`; never show a number that is not from facts.
- Do **not** name the best move yet.
- If no eval is available, keep the generic "does not follow the main line".

### 2. After `done` or `reveal=true`

- Show the solution SAN line (existing behavior).
- Show a "Why this position matters" card from `ScenarioFacts`:
  - the move you played and why it was weak (win% loss, tags),
  - the engine's preferred SAN,
  - the tactical/positional motif,
  - a link to the source game at that ply.
- Optional coach explanation: call the existing coach service with
  `MoveFacts`/`ScenarioFacts`, validate it with the strict validator, cache it,
  and fall back to the template. This is the only LLM path in drills.

### 3. Hints

- Level 1: theme hint from tags (existing).
- Level 2: piece and origin square from the best move (existing).
- Optional level 3: what changed in the position, derived from facts. Still
  deterministic.

## API and frontend

- Keep `POST /api/scenarios/{id}/attempts` backward compatible.
- Add optional fields to `AttemptResult`:
  `why: str | null`, `win_loss: float | null`,
  `source_game_id: int | null`, `source_ply: int | null`.
- Add `GET /api/scenarios/{id}/explanation` returning a cached
  `CoachExplanation` built from `ScenarioFacts` (owner-only via plan 11).
- `DrillsPage.tsx`:
  - render the returned feedback (now naming the right move);
  - add a "Show why" card/button after a wrong move or after `done`/reveal;
  - show win% loss and tags; link to `/games/{source_game_id}` at the source
    ply;
  - keep the solution hidden until `done`/reveal;
  - show "template fallback" if the coach used it.

## Tests

- Unit/integration:
  - wrong first move names the first move and says "top moves";
  - correct first + wrong second names the second move, not the first;
  - accepted alternative first move still ends the drill as solved;
  - no solution is leaked before `done`/`reveal`;
  - `ScenarioFacts` builder converts SAN/POV correctly and populates
    `allowed_san_tokens`;
  - validator rejects invented SAN, percentages or motifs;
  - coach explanation caches and falls back with no key/provider;
  - cross-user scenario/explanation access is forbidden.
- Frontend:
  - wrong second move displays the second move's SAN;
  - "Show why" card appears at the right time;
  - solution remains hidden before done/reveal.

## Acceptance criteria

- Different wrong moves produce different feedback naming the move actually
  played.
- A wrong later move never names an earlier correct move.
- Feedback explains why from deterministic facts, with no invented moves or
  evaluations.
- The solution is only shown after the drill is solved or `reveal=true`.
- The coach explanation is cached and falls back cleanly without a key.
- Existing generation, SRS and alternative-first-move behavior are unchanged.
- `make lint` and the scenario/coach tests pass.
