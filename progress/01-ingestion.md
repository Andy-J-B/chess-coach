# Plan 01 — Chess.com ingestion — DONE

**Status:** complete (unit + integration tests green; live smoke-tested against a
real public account).

## What was built

- `backend/app/ingestion/chesscom_client.py`
  - Thin `httpx.AsyncClient` wrapper: archives + monthly games.
  - Descriptive `User-Agent`, one request at a time per host (`asyncio.Lock`).
  - ETag / `If-None-Match` with 304 handling.
  - Exponential backoff + jitter, honors `Retry-After`, 404 → `UserNotFound`,
    410/3xx handled as empty archive.
- `backend/app/ingestion/pgn_parser.py`
  - Full mainline replay with per-ply `fen_before` / `fen_after` / SAN / UCI.
  - `[%clk H:MM:SS.s]` parsing, `time_spent_ms = prev_clock − after + increment`
    with base time from `180+2` / `600` controls; daily games get null clocks.
  - User color + `win|loss|draw` mapping, result → termination, ECO/opening.
  - Skips non-standard variants, custom start positions, malformed PGNs and
    games shorter than 6 plies.
- `backend/app/ingestion/service.py`
  - `ingest_recent(...)`: newest → oldest archives, time-class filter,
    `max_games` / `max_months`, idempotent upserts by `chesscom_uuid`, bulk move
    insert for new/empty games, ETag cache (`archive_cache`), `last_synced_at`.
  - Returns `IngestResult(new_game_ids, skipped, errors, ...)` for the pipeline.
- CLI: `python -m app.ingestion.cli USER --max-games N --max-months M`.
- Fixtures: 32 synthesized-but-realistic PubAPI games across 3 months, including
  increments, daily, timeout, resignation, checkmate, draws, Chess960, custom
  starts and short games. Generator checked in for reproducibility.
- Tests: parser replay/clock tests, client retry/304/404/429 tests with `respx`,
  DB integration tests for persistence, idempotency and max-games.

## Things to note (API gotchas discovered)

- The live PubAPI always sends `initial_setup` for standard chess, set to the
  **starting FEN**; `fen` is the *current* position. The parser therefore only
  rejects `initial_setup != STARTING_FEN` (not mere presence).
- The PGN `ECO` header is often a whole `ECOUrl`, not `A00`–`E99`. ECO is now
  normalized with a regex; opening name still comes from `ECOUrl`.
- Chess.com does not give a separate `termination` field; it is derived from the
  two result strings.
- Timeout/abandoned games can have very few moves and are skipped for analysis
  but still counted in `IngestResult.skipped`.
- The API can return games from the future relative to the server date (UTC
  boundaries); sorting by `end_time` is still correct.

## Further features / ideas

- Incremental archive fetch using `Last-Modified` in addition to ETag.
- Optional backfill by explicit `year/month` and per-game re-fetch.
- Persist raw PubAPI JSON for audit/replay (currently only PGN + normalized rows).
- Support Chess960 when the analysis board and opening tooling are ready.
- Use `accuracies` from the API as a cross-check once our own accuracy exists.
- Queue-aware rate limiting (one global token bucket) if multiple users sync
  concurrently.
