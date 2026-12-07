# Plan 02 — Engine analysis & eval cache — DONE

**Status:** complete (unit tests with a scripted engine + real Stockfish tests
green; smoke-analysed a real demo game).

## What was built

- `core/chess_utils.py`: `fen_key`, FEN/board helpers, UCI→SAN, PV→SAN,
  material counting.
- `core/winprob.py`: Lichess win probability, mate→cp mapping, mover-POV
  conversion, move accuracy, capped cp loss, classification thresholds.
- `analysis/engine_pool.py`
  - Stockfish pool: one `SimpleEngine` per worker thread (threads avoid macOS
    process-spawn deadlocks; engines are not thread-safe so one per thread).
  - `MultiPV` lines with **White POV** scores (mate preserved), engine version
    probe, crash restart, availability check with a clear `EngineUnavailable`.
  - `ENGINE_DEPTH`, `ENGINE_THREADS`, `ENGINE_HASH_MB`, `ENGINE_POOL_SIZE`.
- `analysis/eval_cache.py`
  - FEN-keyed dedupe + lookup by `(fen_key, engine_version, depth, multipv)`.
  - Parallel misses, batch `INSERT … ON CONFLICT DO NOTHING`.
  - Terminal positions synthesized without the engine (mate → ±10000).
  - Optional "deeper depth satisfies shallower" mode behind config flag.
  - Cache hit/miss/engine-call counters.
- `analysis/move_analyzer.py`
  - Eval before/after, best UCI/PV, second-best, mover-POV win% before/after,
    win loss, accuracy, classification, phase per ply.
  - When the played move is the engine best, `eval_after = eval_before` to
    avoid search noise.
  - Marks games `analyzed`, records `analysis_depth`, updates stats.
- `analysis/phases.py`: opening/middlegame/endgame + endgame material type.
- `analysis/game_stats.py`: ACPL (capped), mean accuracy (MVP choice documented),
  user blunder/mistake/inaccuracy counts, opening eval at ply 20 user POV,
  final phase.
- Tests: win% / mate / accuracy units, phase FENs, scripted cache/analyzer,
  second-run zero-engine-call assertion, real Stockfish pool + analysis test.

## Things to note

- The first engine version probe starts Stockfish once; a fully cached second
  analysis makes zero **analysis** calls (asserted with a scripted engine).
- `EvalCache` stores terminal evaluations too, so checkmate positions are
  deterministic and never hit the engine.
- `MultiPV=2` is enforced by the config, not per call.
- ACPL caps mate swings at 1000 cp; accuracy is arithmetic mean for the MVP
  (volatility weighting is a follow-up).
- Engine scores from python-chess are `PovScore`; conversion to White POV happens
  exactly once in `engine_pool`.

## Further features / ideas

- Volatility-weighted accuracy (Lichess method) instead of arithmetic mean.
- Store engine `Threads`/`Hash` in `position_evals` or engine version string to
  avoid mixing non-deterministic results across configs.
- Opening book / Syzygy tablebase short-circuit for endgames.
- Analyse multiple games' positions in one batch across games (currently game
  sequential, positions parallel).
- Add `ENGINE_MOVETIME` option for very fast bullet analysis.
- Expose cache hit-rate/engine-call counters on `/metrics`.
