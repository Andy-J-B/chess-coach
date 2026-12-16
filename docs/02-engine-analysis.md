# 02 — Engine Analysis & Eval Cache

**Depends on:** 00, 09 (DB), 01 (rows in `moves`; can develop against fixtures)
**Owns:** `backend/app/analysis/`, `backend/app/core/winprob.py`, `backend/app/core/chess_utils.py`
**Blocks:** 03, 04, 05, 06

## Goal
For every ingested game, evaluate every position with Stockfish, cache results by FEN, compute per-move win% loss / accuracy / classification / phase, and per-game stats. Output must be deterministic for a fixed engine version, depth and MultiPV.

## Tasks

### 2.1 Core helpers (do first — other plans import these)
- `core/chess_utils.py`: `fen_key(fen)`, `board_from_fen`, `uci_to_san(fen, uci)`, `pv_to_san(fen, pv_uci)`, `material_count(board)`.
- `core/winprob.py`: `win_pct(cp)`, `win_pct_from_score(score, pov)`, `move_accuracy(win_before, win_after)`, `to_mover_pov(score, color)`, `mate_to_cp(mate)` exactly as defined in 00 §4. Unit-test against known values: cp=0 → 50.0; cp=+100 ≈ 59.1; symmetric around 50.

### 2.2 Engine pool (`engine_pool.py`)
- Wrap `chess.engine.SimpleEngine` (sync) in a process-safe pool of `ENGINE_POOL_SIZE` workers (use `concurrent.futures.ProcessPoolExecutor` or threads each holding one engine; engines are not thread-safe so one per worker). Keep `Threads=1` per engine: multi-threaded search is non-deterministic. Throughput comes from running several single-threaded engines in parallel; `make bench-engine` measures the scaling on the current machine.
- Options: `Threads`, `Hash`, `MultiPV`. Record `engine_version` from `engine.id["name"]`.
- `analyse(fen, depth, multipv) -> list[EngineLine]` (White POV scores via `PovScore.white()`).
- Timeouts + auto-restart of crashed engines; clean shutdown on worker exit.
- Path from `STOCKFISH_PATH` env.

### 2.3 Eval cache (`eval_cache.py`)
- `get_or_compute(fens: list[str], depth, multipv) -> dict[fen_key, list[EngineLine]]`.
- Look up `position_evals` by `(fen_key, engine_version, depth, multipv)`; compute misses in parallel; batch upsert (`ON CONFLICT DO NOTHING`).
- A cached entry with **greater** depth satisfies a request for lower depth (optional optimisation; keep exact-match behaviour as default and flag in config).
- Dedup identical FEN keys within a batch (transpositions, repeated positions).
- Skip engine for terminal positions (checkmate/stalemate): synthesize score (mate in 0 → ±10000 / 0).
- Optionally skip positions seen in first N plies of opening-book where cache is already warm (natural result of caching, no special code).

### 2.4 Move analyzer (`move_analyzer.py`)
For each game (all plies, both colors):
1. Collect FENs: every `fen_before` and the final `fen_after`. (`fen_after[i] == fen_before[i+1]` so evaluate each unique position once.)
2. For ply `i` with mover color `c`:
   - `eval_before` = rank-1 line score of `fen_before` (White POV).
   - `best_uci` = rank-1 PV first move; `best_pv_uci` = full PV (cap 8 plies); `second_best_cp` from rank-2 line if present.
   - `eval_after` = rank-1 score of `fen_after`. (If the played move equals `best_uci`, `eval_after == eval_before` up to search noise — to avoid noise set `eval_after = eval_before` when played == best.)
   - `win_before/win_after` in mover POV; `win_loss = max(0, win_before - win_after)`; `accuracy`.
   - `classification` per 00 §4. `best` only if played == `best_uci`.
3. Persist on `moves` row; set `is_user_move`.
4. Set `games.analysis_depth` and `ingest_status='analyzed'`.

### 2.5 Phases (`phases.py`)
`phase_for(board, ply)`: use non-pawn, non-king piece count (both sides, Lichess Divider-style).
- `endgame` if (queens+rooks+bishops+knights) ≤ 6 total on board, or both sides have no queen and ≤ 8 minor+rook pieces total.
- `opening` if ply ≤ 20 and the position has not hit the endgame/mid-game conditions: pieces on board ≥ 14 AND ply ≤ 20.
- else `middlegame`.
Keep thresholds in config; unit-test on handcrafted FENs. Also `endgame_type(board)` → `"pawn"|"rook"|"minor_piece"|"queen"|"rook_minor"|"mixed"|None` used by plan 03.

### 2.6 Game stats (`game_stats.py`)
Compute `acpl_*` (mean cp loss per move, capped at 1000 cp per move, mate swings capped), `accuracy_*` (use harmonic/volatility-weighted mean per Lichess, or arithmetic mean for MVP — document choice), counts of blunders/mistakes/inaccuracies for the **user** only, `opening_eval_ply20_user_pov`, `final_phase`. `time_trouble_entered_ply` and `endgame_type` are filled by plan 03 (leave null here).

### 2.7 Stage entrypoint
```python
def run(session, user_id: int, game_ids: list[int], depth: int | None = None, progress_cb=None) -> None
```
Process games sequentially, positions in parallel. Report progress per game.

## Performance targets
- Depth 16, MultiPV 2, 4 workers: ≤ 90 s for a 40-move game cold on a 4-core laptop; ≤ 1 s when fully cached.
- Cache hit rate in opening phase should be visibly > 0 for repeated openings.

## Acceptance criteria
- Same game analysed twice → second run makes **zero** engine calls (assert via mock/spy).
- On a fixture game with a known blunder (e.g., hung queen), the blunder is classified `blunder` and `best_uci` is a legal move in `fen_before`.
- `eval_before` of ply i+1 (mover flipped) is consistent with `eval_after` of ply i within the depth noise (just log, don't assert).
- All stored scores respect the White-POV convention (test with mate-in-1 positions for each side).
- Win% / accuracy unit tests pass.

## Tests
- Unit: winprob, mate mapping, phases, fen_key.
- Integration (needs Stockfish; mark `@pytest.mark.engine`): analyse 3 fixture games at depth 10 for speed; golden file with classification counts per game (tolerance via fixed depth/threads=1 for determinism).
- Cache tests with a fake engine returning scripted lines.
