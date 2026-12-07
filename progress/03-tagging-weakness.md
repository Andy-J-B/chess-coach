# Plan 03 — Tactical tagging & weakness aggregation — DONE

**Status:** complete. 90 detector FEN cases (5 positive + 5 negative per
detector), tagger tests, weakness aggregation tests and the full suite
(`144 passed`) are green.

## What was built

### Detectors (`app/tagging/detectors/`)
Every detector is a pure function `detect(board_before, pv, mover) -> list[MotifHit]`
and never calls the engine or an LLM.

- `fork` — after the mover's move one piece attacks ≥2 loose/valuable targets,
  with a PV material win (check or SEE-positive capture) to filter noise.
- `pin` — slider → enemy piece → more valuable piece/king, geometry checked per
  slider type.
- `skewer` — valuable enemy piece in front of another one; an enemy king behind
  the front piece is explicitly a pin, not a skewer.
- `discovered_attack` — a slider newly attacks through the vacated square;
  also emits `double_check` when two pieces give check.
- `back_rank` — checkmate on the back rank with the mated king confined by its
  own pawns.
- `mate_in_n` — PV ends in checkmate; records mate distance.
- `hanging_piece` — enemy piece attacked and undefended (or attacked by a
  cheaper piece) that the engine PV actually captures; SEE must be positive.
- `trapped_piece` — attacked piece with no safe destination (own pieces block,
  every empty square is attacked, captures are unfavourable); PV must capture it.
- `capture_free_material` — SEE-positive capture inside the first four PV plies.
- `exchange.py` — recursive SEE plus `replay`, `collinear` and piece-name helpers.

### Tagger (`app/tagging/tagger.py`)
`tag_game(session, game_id)` implements docs/03 §B:

1. `hung_piece`, motif tags + `allowed_tactic`, and `blundered_mate` for user
   mistakes/blunders (detectors run on the opponent's best reply from
   `fen_after`).
2. `missed_tactic`/motif tags and `missed_mate` (mate in ≤ 6) on user moves with
   `win_loss ≥ 10`, using `best_pv_uci` from `fen_before`.
3. `missed_tactic` on the user's reply when they fail to punish an opponent
   blunder (`details.opponent_blunder_ply`).
4. `time_trouble` per user move below
   `max(30s, 10% × base time)`; first ply stored in
   `game_stats.time_trouble_entered_ply`. Daily games skipped.
5. `lost_won_position`, `failed_conversion`, `failed_to_hold` with the documented
   eval/result/phase conditions.
6. `opening_deviation` + `games.eco/opening_name` from a bundled, auditable SAN
   opening table (longest-prefix match).
7. `game_stats.endgame_type` at the first endgame position via
   `tagging/endgames.py`.

Tag writing is idempotent: existing tags for the game are deleted, then inserted
with a `(move_id, tag, role)` uniqueness guarantee. `games.ingest_status` becomes
`tagged`.

### Weakness aggregation (`app/tagging/weakness.py`)
- `compute_profile(session, user_id, scope, window_games=100)` supports `all`
  plus `bullet`/`blitz`/`rapid`/`daily` scopes and latest-N-game windows.
- Tactic items split by role (`tag:missed_<motif>`, `tag:allowed_<motif>`,
  `tag:hung_piece`); sample size = user moves; label shows occurrences per 100
  moves.
- Opening items require ≥3 games for the ECO/colour, endgame items group by
  material type, plus time-trouble and lost-won-position items.
- `severity = rate × avg_win_loss`; top 15 returned. Items below the minimum
  occurrence threshold get `low_confidence=True`.
- Example move IDs are capped at 10 and sorted by worst win% loss first.
- `run()` recomputes and persists every scope; `persist_profile` replaces the
  row for `(user_id, scope_key)`; `load_profile` reads it back.

## Tests / fixtures
- `tests/fixtures/tactics.yaml`: 90 hand-built cases (5 positive + 5 negative
  per detector) with FEN, PV, expected motifs and a human label.
- `tests/unit/test_detectors.py`: parametrized positives/negatives, registry
  coverage, SEE sanity checks.
- `tests/unit/test_tagger.py`: hung queen → `hung_piece` +
  `allowed_tactic`; missed fork → `fork` + `missed_tactic`; idempotency; time
  trouble and conversion/hold tags.
- `tests/unit/test_weakness.py`: counts/rate/severity/example ordering,
  low-confidence flag, scope filtering, time/endgame/conversion items,
  persistence round-trip.

## Things to note / limitations
- Detectors are heuristic and PV-scoped: they intentionally favour precision
  over recall. The `hanging_piece`/`trapped_piece` detectors look at
  `board_before` and require the PV to actually capture the target.
- `double_check` is emitted by the discovered-attack detector; it is not a
  separate registry entry, so it appears as an additional tag.
- Trap detection approximates enemy mobility with attack masks, ignoring pins
  on the trapped piece.
- Opening book is a small bundled subset (~20 lines), not the full CC0 Lichess
  TSV; unknown openings simply produce no `opening_deviation`.
- Mate distances use python-chess scores (contract currently stores the engine
  mate value as-is), so `missed_mate` uses `abs(mate) ≤ 6`.
- Weakness output uses `low_confidence` instead of dropping <3-occurrence
  items, so consumers can decide whether to hide or label them.

## Further features / ideas
- Vendor the full Lichess `chess-openings` CC0 TSV and return expected book
  moves in `opening_deviation.details`.
- Add detector confidence/details for hints (e.g., exact SEE line, pin axis).
- Track time-trouble blunder rate in-vs-out of trouble as a separate metric.
- Volatility-weighted accuracy and tag-level baselines for plan 04 scoring.
- Store detector versions in `move_tags.details` so re-tagging is auditable.
- Add property-based tests with random legal positions/PVs to catch detector
  crashes (currently exceptions are swallowed per detector).
