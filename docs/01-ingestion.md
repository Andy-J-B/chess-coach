# 01 — Chess.com Ingestion

**Depends on:** 00 (contracts), 09 (DB models; can stub with in-memory repo until ready)
**Owns:** `backend/app/ingestion/`
**Blocks:** 02

## Goal
Given a Chess.com username, fetch the user's recent games from the PubAPI, parse PGNs (including per-move clocks), and persist `users`, `games`, and `moves` rows (moves without evals). Idempotent and polite to the API.

## Decision: client
Write a thin own `httpx.AsyncClient` wrapper (`chesscom_client.py`). The reference wrappers (`JeffreyWardman/chesscom`, `Stupidoodle/chess-com-api`) may be read for endpoint coverage, but do not add them as dependencies (unknown maintenance, and we need ETag and rate-limit control).

## PubAPI facts to implement against
- `GET https://api.chess.com/pub/player/{username}/games/archives` → `{"archives": ["https://api.chess.com/pub/player/x/games/2026/11", ...]}`
- `GET https://api.chess.com/pub/player/{username}/games/{YYYY}/{MM}` → `{"games": [ {url, pgn, time_control, time_class, rated, rules, end_time, uuid, white:{username,rating,result}, black:{...}, accuracies?, initial_setup, fen} ]}`
- A descriptive `User-Agent` header with contact info is required (config `CHESSCOM_USER_AGENT`).
- 404 on unknown player → raise `UserNotFound`. 429 → exponential backoff with jitter, honor `Retry-After`. 410/301 handled gracefully.
- Send `If-None-Match` using stored ETag per archive URL (store in a small `archive_cache` table or on `users` JSON column; add to migration via plan 09 request) and treat 304 as "no change".
- Serialize requests per host (concurrency 1) as Chess.com asks for no parallel hammering.

## Tasks
1. `chesscom_client.py`: `list_archives(username)`, `get_month(username, year, month)`; typed pydantic response models `ChessComGame`; retries; ETag cache; unit-tested with `respx`.
2. `pgn_parser.py`: `parse_game(chesscom_game, username) -> ParsedGame` using `python-chess`:
   - Replay mainline; for each ply produce `ParsedMove(ply, color, san, uci, fen_before, fen_after, clock_ms_after, time_spent_ms)`.
   - Parse `[%clk H:MM:SS.s]` comments to ms. Compute `time_spent_ms = prev_clock_same_color - clock_after + increment`, where increment is parsed from `time_control` (`"180+2"`, `"600"`, `"1/86400"` daily → clocks null).
   - Extract ECO / opening name from PGN headers (`ECO`, `ECOUrl`) when present.
   - Determine `user_color` (case-insensitive username match) and `user_result` (`win|loss|draw`) from the `result` strings (`win`, `checkmated`, `resigned`, `timeout`, `stalemate`, `agreed`, `repetition`, `insufficient`, `50move`, `abandoned`, `timevsinsufficient`).
   - Skip and log (do not crash) non-standard variants: only `rules == "chess"` ingested; skip games with `initial_setup`/`fen` custom start (Chess960) in MVP.
3. `service.py`: `ingest_recent(user_id, username, max_games=100, max_months=6, time_classes=None) -> IngestResult(new_game_ids, skipped, errors)`:
   - Walk archives newest → oldest until `max_games` reached or `max_months` exhausted.
   - Upsert user; upsert games by `chesscom_uuid`; bulk insert moves for **new** games only.
   - Update `users.last_synced_at`.
   - Expose `run(user_id, game_ids)` pipeline hook? (No: ingestion is stage 1; it returns the new game ids that the pipeline passes to stage 2.)
4. CLI helper: `python -m app.ingestion.cli <username> --max-games 20` for manual testing (prints summary).

## Interfaces exported
```python
async def ingest_recent(session, username: str, max_games: int = 100,
                        max_months: int = 6, time_classes: list[str] | None = None) -> IngestResult
def parse_game(game: ChessComGame, username: str) -> ParsedGame
```

## Edge cases to handle & test
- Games with no clock comments (daily games) → clock fields null.
- Games ending in abandonment/timeouts with very few moves; ignore games with < 6 plies for analysis (`ingest_status='skipped_short'` is NOT in schema → just don't persist them, count in `skipped`).
- Username casing; renamed/closed accounts.
- Duplicate fetch of same month; re-run must create zero duplicates.
- A month cut off by `max_games` must not have its ETag reused: cache rows carry a
  `complete` flag, and only complete, unfiltered months are sent as
  `If-None-Match`. This lets a later sync fetch the rest of the month instead of
  getting a 304 forever.
- PGN with `{[%clk ...]}` and `{[%evp ...]}` comments, NAGs, or variations.

## Acceptance criteria
- Running ingest twice for the same user inserts zero new rows the second time and makes only conditional requests (304) for unchanged archives.
- For a recorded fixture month (≥ 20 games), every stored `moves` row replays to the stored `fen_after`, and the last `fen_after` matches `python-chess` board state.
- `time_spent_ms` is non-negative and sums sensibly (≤ base time + increments × moves) on fixtures.
- 429 and 404 paths covered by tests.

## Tests
- Unit: PGN parser on 5+ fixture games incl. increment, no-increment, daily, checkmate, timeout, resignation.
- Unit: client retry/backoff with `respx`.
- Integration: ingest fixture into test Postgres; verify counts and idempotency.
- Fixtures: save real API JSON responses into `tests/fixtures/chesscom/`. Do not hit the live API in CI.
