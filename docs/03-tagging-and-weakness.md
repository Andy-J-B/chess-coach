# 03 — Mistake Tagging & Weakness Aggregation

**Depends on:** 00, 02 (analyzed `moves`, helpers), 09
**Owns:** `backend/app/tagging/`
**Blocks:** 04, 05, 06

## Goal
Turn engine deltas into semantic labels (what kind of mistake/missed chance was it?) and aggregate them into a ranked, statistically sane weakness profile per user.

**All logic is deterministic** `python-chess` code on top of engine PVs. Do **not** copy code from `lichess-puzzler` (AGPL); you may read its README for the list of motifs and reimplement from scratch.

## Part A — Tactical motif detectors (`detectors/`)
Each detector is a pure function with the signature:
```python
def detect(board_before: chess.Board, pv: list[chess.Move], mover: chess.Color) -> list[MotifHit]
# MotifHit(motif: str, squares: list[str], pieces: list[str], details: dict)
```
where `pv` is the engine line to analyze (the best line for "missed" motifs; the opponent's best reply line for "allowed" motifs). Replay `pv` on a copy of the board; inspect the position after the first 1–3 plies.

MVP detectors (one file each, with ≥ 5 positive & 5 negative FEN tests each):
| Motif | Rule sketch |
|---|---|
| `fork` | After mover's move, one piece attacks ≥ 2 enemy pieces each worth ≥ the forking piece or undefended/king, and the PV wins material |
| `pin` | Absolute or relative pin created/exploited: enemy piece on a line between slider and a more valuable piece/king |
| `skewer` | Slider attacks valuable piece that must move, exposing a piece behind |
| `discovered_attack` | Moving piece unblocks own slider attacking a target; includes `double_check` |
| `back_rank` | Mate delivered to a king confined by own pawns on back rank |
| `mate_in_n` | PV ends in checkmate within N plies (record N) |
| `hanging_piece` | Enemy piece attacked and undefended (or attacked by lesser piece) and PV captures it |
| `trapped_piece` | Attacked piece with no safe squares |
| `capture_free_material` | Net material gain via SEE-like exchange evaluation |
Implement a helper `see(board, move)` (static exchange evaluation) in `tagging/exchange.py`; used by multiple detectors. Piece values: P1 N3 B3 R5 Q9.

## Part B — Move-level tagger (`tagger.py`)
```python
def tag_game(session, game_id: int) -> None   # writes move_tags
def tag_move(move_row, game_ctx) -> list[Tag]
```
Only tag **user** moves (and opponent moves only for `missed_tactic` context where the user could punish an opponent mistake — see below). Rules (thresholds in config):

1. **Mistake causes** (for user moves with `classification in {mistake, blunder}`):
   - `hung_piece`: after played move, opponent's best reply (from `fen_after` rank-1 PV) captures material with SEE ≥ 2 and the piece was lost without compensation.
   - `allowed_tactic`: run detectors on opponent's best PV from `fen_after`; tag the motif(s) found (role `mistake_cause`, e.g. tag `fork`, details includes `allowed: true`).
   - `blundered_mate`: opponent's best line from `fen_after` is a forced mate for them, and `eval_before` was not.
2. **Missed opportunities** (for user moves where `win_loss ≥ 10` AND the engine best move was materially/mate better):
   - `missed_tactic`: run detectors on `best_pv_uci` from `fen_before`; tag found motifs with role `missed_opportunity`.
   - `missed_mate`: best line is mate in ≤ 6 and the user didn't play it.
3. **Opponent mistakes the user failed to punish:** for each opponent move classified mistake/blunder at ply p, check the user's reply at p+1: if user's `win_loss ≥ 10` → tag the **user's** move at p+1 with `missed_tactic` and `details.opponent_blunder_ply=p`.
4. **Time trouble:** per game, define `time_trouble` for the user when `clock_ms_after < max(30_000, 0.1 × base_time_ms)` (base from `time_control`). Tag each user move in that state with `time_trouble` (role `context`); store first ply in `game_stats.time_trouble_entered_ply`. Skip for daily/untimed games.
5. **Conversion/hold:**
   - `lost_won_position`: user's mover-POV eval ≥ +300cp (win% ≥ ~75) before the move and after the move ≤ +100cp (or game result not win while eval was ≥ +500 for ≥ 5 consecutive user moves). Tag the first move causing the drop.
   - `failed_conversion` (endgame phase only, +200cp before, result not win) and `failed_to_hold` (eval within ±50 before; after ≤ -300).
6. **Openings (`openings.py`):** map the game's first plies to ECO/opening using a bundled opening dataset (e.g. the Lichess `chess-openings` TSV — check its license, CC0). Provide `opening_for(moves_uci) -> (eco, name, ply_of_departure)`. Tag the first user move that leaves known theory *and* has `win_loss ≥ 5` as `opening_deviation` (details: expected book moves, ECO). Update `games.eco/opening_name`.
7. **Endgame typing (`endgames.py`):** at first endgame-phase position, compute `endgame_type` (function from plan 02) and save to `game_stats.endgame_type`.

One move may get several tags. Tag writing is idempotent (delete existing tags for the game, then insert). Update `games.ingest_status='tagged'`.

## Part C — Weakness aggregation (`weakness.py`)
```python
def compute_profile(session, user_id: int, scope: str = "all", window_games: int = 100) -> list[WeaknessItem]
```
Scopes: `"all"`, plus per `time_class` (`blitz`, `rapid`, `bullet`).
Categories and keys (see `WeaknessItem` in 00 §6):
- **tactic**: per tag key `tag:<motif>` split by role (`tag:missed_fork`, `tag:allowed_fork`, `tag:hung_piece` …). `sample_size` = number of user moves in window; `rate` per 100 moves in `label` text.
- **opening**: key `opening:<ECO>:<color>`; occurrences = games with deviation or avg ply-20 eval < -50cp; `sample_size` = games with that ECO/color; require ≥ 3 games.
- **endgame**: key `endgame:<type>`; occurrences = games in that endgame type with `failed_conversion|failed_to_hold`; sample = games reaching that endgame.
- **time**: key `time:trouble`; occurrences = games entering time trouble; plus avg blunder rate in vs out of time trouble.
- **conversion**: key `conversion:lost_won`.
Rules:
- Minimum evidence: items with `occurrences < 3` or tiny samples are dropped or flagged (add `low_confidence` to label).
- `severity = rate × avg_win_loss`; sort descending; return top 15.
- Persist to `weakness_profiles` (replace for scope/user). Store ≤ 10 `example_move_ids` per item, worst `win_loss` first.
- `run(session, user_id, game_ids)` stage entrypoint recomputes profiles after tagging.

## Acceptance criteria
- Each detector passes its positive/negative FEN suites (≥ 90 % precision on the hand-built set).
- Tagging a fixture game with a known hung queen yields `hung_piece`; with a known missed fork yields `missed_tactic` + `fork` (role `missed_opportunity`).
- Re-running `tag_game` produces identical rows (idempotent).
- `compute_profile` on a synthetic dataset yields the expected ranking and respects minimum-sample rules.
- No LLM calls anywhere in this module.

## Tests
- Detector tests with FEN fixtures in `tests/fixtures/tactics.yaml` (fen, pv, expected motifs).
- Tagger tests on 5 analyzed fixture games (store analyzed rows as JSON so tests don't need Stockfish).
- Aggregation tests with factory-generated `moves` + `move_tags`.
