# 12 — Incremental Sync, Coverage & Focus

**Depends on:** 00, 01 (ingestion), 07 (jobs), 11 (accounts)
**Owns:** `backend/app/ingestion/`, `backend/app/jobs/pipeline.py`, sync status
API/schema, frontend sync controls

**Status:** planned. Nothing in this plan is implemented yet.

## Goal

Once a user is logged in:

- Do not re-fetch or re-analyse games we already have.
- Pick up new games when they return, without a full historical sync.
- Show what is happening: checking archives, fetching recent games, analysing,
  tagging, scoring, building drills, or "up to date".
- Show how much data the account is actually using: games, moves, per time
  class, oldest/newest game, and whether all available history is fetched.
- Let the user focus on one time class (bullet/blitz/rapid/daily) and fetch a
  deeper sample of that mode only.

## Current behavior (and its limits)

- `SyncRequest` defaults: `max_games=50`, `months=3`, `time_classes=None`.
- `_stage_ingest` passes `max_games=50`, `months=3`.
- `ingest_recent`:
  - sorts archives newest-first and takes `max_months`;
  - sorts each month's games newest-first;
  - filters by `time_classes` if provided;
  - stops when **newly created** games reach `max_games`.
- ETag/`complete` cache per user/month avoids re-downloading unchanged months.
- Pipeline analyses every `ingested` game, tags every `analyzed` game, scores the
  latest 50 games per scope, ranks weaknesses over the latest 100 games, and
  generates up to 20 drills.
- Status exists only in `jobs` (`status`, `stage`, `progress`); the frontend
  polls the job endpoint. `users.last_synced_at` is the only persistent sync
  marker.
- There is no per-mode target, no coverage endpoint, no focus selector, and no
  distinction between "all history fetched" and "we fetched a recent sample".

### Why the current `max_games` is misleading

`max_games` counts only **newly inserted** games, not games considered or games
analysed. On a first sync it can stop in the middle of a month. On a repeat sync
it starts at zero and walks all `max_months`, even when there is nothing new.
It is also global: a high-volume mode can consume the whole budget and starve a
second mode.

## Target semantics

Replace `max_games` as the primary knob with per-mode targets:

```text
SyncRequest {
  focus: "all" | "bullet" | "blitz" | "rapid" | "daily" = "all",
  target_games: int = 50,           # per selected time class on a full sync
  focus_target_games: int = 150,    # when focus != "all"
  max_months: int = 24,             # safety cap, not the target
  include_unrated: bool = true
}
```

Rules:

- `focus="all"`: aim for `target_games` **for each time class the player has
  played**, not 50 games total.
- `focus="blitz"` (etc.): only that class, target `focus_target_games`; scan as
  deep as needed up to `max_months` or the end of the archive list.
- "Fewer games than target" is normal. Return the counts and
  `history_complete=false`; never error.
- Keep `max_games` and `months` accepted for one release as aliases
  (`max_games` → `target_games`, `months` → `max_months`) so existing clients
  and tests keep working.
- Count *eligible games seen per class* and *games stored per class*, not only
  newly inserted rows.

This directly answers the product request: with `target_games=50`, a full sync
tries to get about 50 recent games in each mode; focusing on one mode can target
150 of that mode without spending the budget on the others.

## Chess.com profile preflight

Before scanning archives, call the existing `get_player(username)` endpoint and
store the result in the sync status:

- `status` (for example `closed:fair_play_violations`),
- `last_online`,
- `joined`,
- profile URL.

This is not a security check; it is a diagnostic. If Chess.com reports a closed
account, or `last_online` is older than the newest archive, the sync should say
so instead of implying that the latest month was fetched:

```text
Chess.com reports this account as closed (fair play). No public games are
available after the newest archive we can see (2026/04).
```

The status response should also include `newest_archive` and
`months_with_zero_games`, so a user can distinguish:

- "we only fetched 3 months" (our setting),
- "Chess.com has no games in those months" (their data),
- "the account is closed/private" (their profile).

A closed or empty profile is not an infrastructure failure; it is a successful
sync with zero new games. Do not mark the job failed.

## Incremental algorithm

1. Load the user, current coverage and `archive_cache` rows.
2. `list_archives()`; process newest → oldest.
3. Always inspect the newest archive so games played since the last visit are
   seen. Older archives are only fetched while a selected class still needs
   games.
4. For each archive:
   - If the month is cached `complete`, the ETag matches, and every selected
     class already has enough games, skip it.
   - Otherwise fetch the month (conditional GET when possible).
   - Sort games newest-first by `end_time`.
   - Skip games that are the wrong time class, unrated (if configured), wrong
     `rules`, or too short for analysis.
   - Upsert by `chesscom_uuid`; insert moves only for new or move-less games.
   - Increment per-class `seen`, `stored`, `new`, `already_present`.
   - Stop a class once it reaches its target, but continue scanning for other
     selected classes.
5. Stop when all selected classes are satisfied or no archives remain. Mark a
   month `complete` only when it was fully scanned for the selection.
6. Persist `users.last_synced_at` and the sync result on success.
7. Run the pipeline only for new/unanalysed rows:
   - analysis: `ingest_status='ingested'` (existing behavior), capped at
     `SYNC_MAX_ANALYSIS_GAMES` per sync and newest-first so a failed run cannot
     create an unbounded backlog; the remainder drains on later syncs;
   - tagging: `ingest_status='analyzed'`;
   - scoring/weakness/drills: idempotent recompute for affected scopes.

A game that is already `analyzed`/`tagged` is never re-analysed unless
`analysis_depth` increases or an explicit `reanalyze_game` job is queued.

## Sync state and status API

Add one row per user (a one-row state table is simpler and cheaper than deriving
everything from job history):

```sql
user_sync_state (
  user_id             PK FK users.id ON DELETE CASCADE,
  job_id              FK jobs.id NULL,
  status              TEXT NOT NULL,   -- idle|queued|running|succeeded|failed
  stage               TEXT NULL,        -- checking_archives|fetching_games|analysing|tagging|scoring|building_drills|done
  message             TEXT NULL,        -- user-facing status line
  progress            REAL NOT NULL DEFAULT 0,
  started_at          TIMESTAMPTZ NULL,
  finished_at         TIMESTAMPTZ NULL,
  last_success_at     TIMESTAMPTZ NULL,
  last_error          TEXT NULL,
  new_games_last_sync INT NOT NULL DEFAULT 0,
  focus               TEXT NULL,
  target_games        INT NULL,
  history_complete    BOOLEAN NOT NULL DEFAULT false,
  coverage            JSONB NULL        -- optional denormalized snapshot
)
```

Coverage itself should be computed from `games` and `moves` (the source of
truth), not only from a JSON snapshot:

```text
GET /api/me/sync/status
{
  "state": "running",
  "stage": "analysing",
  "message": "Analysing 12 new games (3/12)",
  "progress": 0.42,
  "started_at": "...",
  "finished_at": null,
  "error": null,
  "last_success_at": "...",
  "new_games_last_sync": 12,
  "history": {
    "months_scanned": 4,
    "months_complete": 3,
    "oldest_archive": "2026/01",
    "newest_archive": "2026/04",
    "history_complete": false
  },
  "coverage": {
    "total": {
      "games": 47,
      "analysed": 47,
      "tagged": 47,
      "user_moves": 1283,
      "oldest_game": "...",
      "newest_game": "..."
    },
    "by_time_class": {
      "rapid": {"games": 28, "analysed": 28, "user_moves": 910, ...},
      "blitz": {"games": 1, "analysed": 1, "user_moves": 28, ...}
    }
  }
}
```

- `GET /api/jobs/{job_id}` stays for debugging, but the product UI should use
  `/api/me/sync/status`.
- `GET /api/me/sync/history` (optional) lists recent sync jobs.
- `POST /api/me/sync` enqueues a sync and returns the existing job id if a
  queued/running sync already exists (`enqueue_single_flight`).
- Coverage queries use `games(user_id, time_class, end_time)` and
  `moves(game_id, is_user_move)` indexes.
- Add `window_games` to the weaknesses response, mirroring skills, so the UI can
  say how many games a score is based on.

## On-login behavior

- After login/signup, enqueue a sync with `focus="all"` and the configured
  targets. Do not block the auth response.
- If a successful sync finished very recently (`SYNC_MIN_INTERVAL`, e.g. 5
  minutes), skip unless the user explicitly asks for a sync; show "Up to date".
- A login check should still inspect the newest month cheaply (ETag) so games
  played since the last visit are picked up.
- Frontend polls status every 2 seconds while queued/running; stops on
  `succeeded`/`failed`; invalidates games, skills, weaknesses and scenarios on
  success.
- Status copy examples:
  - "Checking Chess.com…"
  - "Fetching 12 new games…"
  - "Analysing 3/12…"
  - "Tagging mistakes…"
  - "Scoring and building drills…"
  - "Up to date — 47 games, 1,283 moves"
  - "Fetched all available history"

## Focus selector (frontend)

- Add a segmented control on the home sync form and dashboard header:
  **All / Bullet / Blitz / Rapid / Daily**.
- Send `focus` in `POST /api/me/sync`.
- Show the target next to the control: "up to 150 blitz games" or "up to 50 per
  mode".
- If the mode has fewer games than the target, show "Only 12 blitz games
  available; using all".
- Dashboard coverage card shows per-mode games/moves and the scoring window, so
  a user can see why a mode with one game has a tiny sample.

## Scoring window alignment

Ingestion target and scoring window are separate concepts. The current
`scoring_window_games` is 50 and the weakness window is 100.

- Keep the distinction explicit in the UI: "150 fetched / last 50 scored".
- For a focused 150-game sync, either score the focused window (configurable,
  e.g. `SCORING_WINDOW_GAMES=150`) or keep 50 for recency. Do not silently
  claim that all fetched games were used.
- Recommended default: keep 50 for stable trend comparisons and expose a
  `window` query parameter for diagnostics. If the product wants deeper focused
  stats, raise the window for that scope and show the change in confidence.

## Migration

`backend/alembic/versions/0007_sync_state.py`:

- create `user_sync_state`;
- add per-month counts to `archive_cache` (`games_seen`, `games_stored`,
  `last_game_end_time`) if useful for debugging;
- add `games(user_id, time_class, end_time)` and
  `moves(game_id, is_user_move)` indexes;
- update the drift test.

## Tests

- Unit (fake Chess.com client):
  - per-class targets with mixed months;
  - fewer games than target does not error;
  - focus only includes the selected class;
  - newest-first ordering and stop conditions;
  - repeat sync creates no duplicates and only new games are analysed;
  - ETag 304 months are skipped correctly;
  - newest month is still inspected for new games.
- Integration:
  - first sync with `target_games=50` per class;
  - second sync adds only new games; analysis count matches new games;
  - status transitions and coverage counts;
  - focus=blitz with a 150 target;
  - warnings do not fail the job; infrastructure errors do.
- Frontend: focus selector body, status polling, "up to date" copy, coverage
  table, low-sample warning.

## Acceptance criteria

- A login with no new games completes quickly, shows "up to date", and creates
  no duplicate rows.
- A first focused sync fetches the latest N games of that mode (or all
  available) and no other modes.
- A default sync fetches up to N games per played mode, not N total.
- Status shows fetching/analysing/tagging/scoring/drills and coverage counts.
- Existing data is never deleted or re-fetched unnecessarily.
- The pipeline remains idempotent, single-flight per user, and safe to retry.
- `make lint`, the relevant tests, the OpenAPI snapshot and frontend types pass.
