# 05 — Scenario (Drill) Generator

**Depends on:** 00, 02 (`moves`, engine pool + cache), 03 (tags, weakness profile)
**Owns:** `backend/app/scenarios/`

## Goal
Convert the user's real mistakes and recurring weaknesses into interactive board drills that are **engine-verified, unambiguous and de-duplicated**, and schedule them with simple spaced repetition.

## Scenario types
| `scenario_type` | Source | Start position | Goal |
|---|---|---|---|
| `blunder_fix` | user move with `classification=blunder` (or mistake with win_loss ≥ 15) | `fen_before` | `find_best_move` |
| `missed_tactic` | moves tagged `missed_tactic` | `fen_before` | `win_material` or `force_mate` |
| `recurring_motif` | top weakness items of category `tactic` | positions from several games sharing the tag | `find_best_move` |
| `endgame_drill` | games tagged `failed_conversion`/`failed_to_hold`; first endgame position where eval was winning | position at the start of the missed conversion | `convert_advantage` / `hold_position` |
| `opening_repair` | `opening_deviation` | `fen_before` of the deviation move | `find_best_move` (book/engine move) |

## Generation pipeline (`generator.py`)
```python
def generate(
    session,
    user_id: int,
    count: int = 20,
    focus_tags: list[str] | None = None,
    *,
    focus_key: str | None = None,
) -> list[Scenario]
```
1. Candidate selection: read `weakness_profiles`; take the top five items **across all
   categories**, load matching moves (plus the top moves by win% lost), and interleave the
   candidate list across weakness ranks. This stops a long tail of tactical blunders from
   crowding out an opening, endgame, time or conversion weakness. If `focus_key` is
   provided, restrict to that one weakness; `focus_tags` remains a tag-name filter.
2. For each candidate build a `Scenario` draft: `fen=fen_before`, `side_to_move`, theme tags from `move_tags`, difficulty heuristic (see below), `source_game_id/ply`. Situation-led drills put the defining tag first (`opening_deviation`, `failed_conversion`, `failed_to_hold`) and append the ECO/endgame type, so hints and filters stay on-topic.
3. **Validate with engine** (`validator.py`) — a draft is discarded if validation fails:
   - Analyze `fen` with MultiPV=3 at depth ≥ depth used in plan 02 + 2 (use cache).
   - `accepted_moves` = all root moves whose win% (mover POV) is within **3 percentage points** of the best.
   - Reject if the best move is not clearly better than the user's played mistake (gap < 10 win%): not a real lesson.
   - Reject if `accepted_moves` has more than 3 moves for tactic goals (position too "open"); allow for `endgame_drill`.
   - For `FORCE_MATE`: best line must be a forced mate ≤ 5 moves.
   - Build `solution_pv_uci` from rank-1 PV, trimmed to ≤ 8 plies, and ensure it replays legally.
   - Reject positions where side to move is in a trivially winning/lost state (|eval| > 800 cp **before** the move for non-conversion drills) unless goal is conversion.
   - Reject duplicates by `(user_id, fen_key, scenario_type)`.
4. **Hints:** deterministic. `hint.level1` = theme text from tags ("Look for a fork"); opening repairs use the stored ECO/name ("Recall the Caro-Kann Defense (B12) main line…"); `hint.level2` = piece/square hint from best move origin square ("Move the knight"). No LLM needed.
5. **Difficulty (1–5):** from rating of the user, number of accepted moves, PV length, `gap` between best and second best, motif complexity. Document the formula in code.
6. Mix: interleaving guarantees every top-five weakness gets a turn; cap 3 scenarios per source game.
7. Persist to `scenarios`.

### Weakness key → drill mapping

`app/scenarios/focus.py` translates weakness keys for generation, the SRS queue and
the frontend focus filter:

| Weakness key | Scenario | Theme / match |
|---|---|---|
| `tag:missed_fork` | `missed_tactic` / `recurring_motif` | `fork` |
| `tag:allowed_fork` | `blunder_fix` | `fork` |
| `opening:B12:black` | `opening_repair` | `opening_deviation` + `B12` |
| `endgame:rook` | `endgame_drill` | `failed_conversion`/`failed_to_hold` + `rook` |
| `time:trouble` | `blunder_fix` | `time_trouble` |
| `conversion:lost_won` | `blunder_fix` / `endgame_drill` | `lost_won_position` |

Openings with only a bad ply-20 evaluation but no `opening_deviation` example still have
no drillable position; the queue reports that focus as empty rather than showing
unrelated drills.

## Attempt evaluation (`validator.py`)
```python
def evaluate_attempt(scenario: Scenario, moves_uci: list[str]) -> AttemptResult
# AttemptResult(correct: bool, accepted: bool, feedback: str, next_opponent_move: str|None,
#               done: bool, solution_pv: list[str]|None)
```
- Multi-step scenarios: after user's first accepted move, play the opponent reply from `solution_pv_uci[1]` (if user's move equals pv[0]) or **engine-reply** with cached analysis if user chose another accepted move; continue until PV exhausted or goal met.
- Feedback strings are templated (e.g. "Correct: Nxe5 wins a piece." / "Not best: Qd2 loses ~18% win chance; try again"). Compute loss for non-accepted moves by engine lookup.
- Never reveal solution before `done` unless the user requests (API flag `reveal=true`).

## Spaced repetition (`srs.py`)
Leitner boxes 1–5 with intervals `[0, 1, 3, 7, 21]` days. Correct → box+1 (max 5); incorrect → box 1. `due_at = now + interval`. Queue = scenarios never attempted (ordered by weakness severity) + due scenarios (oldest first). Pure function `next_box(box, correct)`; `queue(user_id, limit)` repository function.

## Stretch (only if time)
- Pull additional puzzles from the Lichess open puzzle DB filtered by a weakness theme and user rating ± 200, mapping Lichess themes to our tag vocabulary. (Check license: CC0.)
- "Replay full game from this mistake" mode (play vs engine from scenario position at limited strength).

## Acceptance criteria
- Every persisted scenario: FEN legal; `accepted_moves` non-empty and all legal; `solution_pv_uci` replays legally; engine validation re-run gives the same accepted set (determinism).
- Playing every move in `accepted_moves` is judged correct; any other legal move judged incorrect.
- Duplicate generation run adds 0 rows.
- SRS box transitions covered by tests; queue ordering test.

## Tests
- Unit: validator with scripted engine outputs (fake `EvalCache`).
- Unit: `evaluate_attempt` for single-step, multi-step, wrong-move paths.
- Integration (`@pytest.mark.engine`): generate from fixture analyzed games, check invariants above.
