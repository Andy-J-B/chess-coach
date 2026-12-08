# Scenario generation, validation and SRS

`docs/05` owns this module. This note records the MVP decisions.

## Generation (`generator.py`)

- Candidates are the user's moves ordered by `win_loss` (worst first), capped at
  200. Moves matching a top weakness motif are ranked first.
- Each candidate becomes a draft with `fen=fen_before`, `side_to_move` from the
  FEN, theme tags from `move_tags` (tactical motifs first, then situations, max
  3) and a source `(game_id, ply)`.
- Mapping follows the docs table:
  - `failed_conversion` / `failed_to_hold` → `endgame_drill`
    (`convert_advantage` / `hold_position`).
  - `opening_deviation` → `opening_repair` (`find_best_move`).
  - missed motif (`missed_mate` or role `missed_opportunity`) →
    `missed_tactic` (`force_mate` / `win_material`), or `recurring_motif` when
    the move shares a top-5 weakness motif.
  - `blunder`, or `mistake` with `win_loss ≥ 15` → `blunder_fix`.
- De-duplicate by `(fen_key, scenario_type)` within a run and against persisted
  rows; cap 3 scenarios per source game.

## Validation (`validator.py`)

Engine snapshot is MultiPV=3 at `depth + scenario_validation_extra_depth`.

- `accepted_moves` = root moves within **3 win%** of the best (mover POV).
- Reject when the best move gains < **10 win%** over the user's played move;
  there is no lesson.
- Reject more than 3 accepted moves unless the goal is conversion/hold.
- `force_mate` requires a mate in ≤ 5 moves.
- Reject non-conversion positions with `|eval| > 800cp` (White POV converted to
  mover POV) — trivially decided positions are not drills.
- `solution_pv_uci` is the rank-1 PV trimmed to 8 plies and replayed to prove
  legality.
- Any engine failure drops that draft instead of failing the batch.

### Difficulty (1–5)

Start at 1; add 1 for user rating ≥ 1600, >1 accepted move, PV length ≥ 4,
best-vs-second gap < 20 win%, or a “hard” motif (`discovered_attack`,
`double_check`, `back_rank`, `mate_in_n`, `skewer`, `trapped_piece`). Clamp to
1–5.

### Hints

Deterministic: level 1 is a motif sentence from the tag vocabulary, level 2
names the piece and origin square of the best move. No model calls.

## Attempts (`evaluate_attempt`)

- `moves_uci` contains the user's moves only; opponent replies come back as
  `next_opponent_move` from the stored PV.
- Any accepted first move is correct. If it is not PV[0] the drill ends there
  because the stored PV belongs to another branch (see limitations).
- Matching PV[0] steps through every second PV move (the user's moves); `done`
  is true when the PV is exhausted.
- `solution_pv` is returned only when `done` or `reveal=true`.
- Box and due date are computed from the previous attempt and returned with the
  result.

## Spaced repetition (`srs.py`)

Leitner boxes 1–5 with intervals `[0, 1, 3, 7, 21]` days. Correct promotes one
box (max 5), wrong resets to 1. `queue` returns never-attempted scenarios
ordered by weakness severity, then due scenarios oldest-first.

## Limitations

- Alternative accepted first moves end the drill instead of continuing with an
  engine-chosen reply; that needs a cached engine lookup at attempt time.
- The “≥40% from top-3 weaknesses” mix target is approximated by ranking, not
  enforced as a quota.
- Candidate ranking uses `win_loss` rather than reading `example_move_ids` from
  the weakness profile; the same moves are usually in both sets.
- `recurring_motif` requires a stored weakness profile or computes one on the
  fly; it does not yet require the same motif to appear in several games.
