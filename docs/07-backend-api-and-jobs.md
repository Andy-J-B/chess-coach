# 07 — Backend API & Job Orchestration

**Depends on:** 00, 09 (DB). Can stub each module's `run()` until modules land. Integrates 01–06.
**Owns:** `backend/app/api/`, `backend/app/jobs/`

## Goal
Expose the REST API consumed by the frontend (plan 08) and run the sync pipeline as background jobs with progress reporting.

## Part A — Job system (`jobs/`)
- `queue.py`: `enqueue(session, kind, payload, user_id) -> job_id`; `claim_next(session, worker_id)` using `SELECT ... FOR UPDATE SKIP LOCKED`; `update_progress(job_id, stage, progress)` (also bumps `heartbeat_at`); `complete/fail`.
- `worker.py`: `python -m app.jobs.worker` loop; poll interval 1 s; graceful SIGTERM; recover stale `running` jobs (`heartbeat_at` older than `JOB_STALE_TIMEOUT_S`, falling back to `started_at` → requeue up to 3 attempts). A job that keeps calling `update_progress` is never considered stale, so a second worker cannot steal a long analysis.
- `pipeline.py`: job kind `sync_user` payload `{username, max_games, months, time_classes}`:
  1. `ingestion.service.ingest_recent` → new game ids (stage "ingest", progress 0–15%)
  2. `analysis.run(session, user_id, game_ids)` (15–70%, per-game progress). At most `SYNC_MAX_ANALYSIS_GAMES` (default 100, `0` = unlimited) games are analysed per sync, newest first; `analysis.backlog`/`analysis.deferred` in `jobs.timings` show what remains.
  3. `tagging.tagger.tag_game` per game + `tagging.weakness.run` (70–80%)
  4. `scoring.service.run` (80–90%)
  5. `scenarios.generator.generate(count=20)` (90–100%)
  Each stage idempotent; if a stage throws for a single game, record warning in job (`error` holds JSON list of warnings) and continue; whole-job failure only for infrastructure errors / `UserNotFound`.
- Also job kinds: `reanalyze_game` (payload `game_id`, `depth`), `generate_scenarios`.
- Single-flight: a second `sync_user` for the same user while one is queued/running returns the existing job id.

### Timing and profiling
Every worker run records structured timings in `jobs.timings` and logs one
`job_timing {...}` JSON line. The shape is:

```json
{
  "durations_s": {"job.total": 3921.2, "stage.analysis": 3774.8, "analysis.engine": 3610.1},
  "counts": {"analysis.games": 200, "analysis.moves": 15132, "engine.positions": 2400},
  "meta": {"kind": "sync_user", "engine.depth": 16, "engine.pool_size": 4}
}
```

- `stage.*` timers are the pipeline stages and include their progress commits.
- `analysis.cache_load`, `analysis.engine`, `analysis.cache_store` split a game
  between Postgres and Stockfish; `scenario.*` gives the same split for drill
  validation at the deeper validation depth (measured ~2.5 s per position at
  depth 18 / MultiPV 3, so ~50–75 s for a count=20 run — a small share next to
  analysis).
- `timed()`/`incr()` are no-ops outside a collector, so library code and unit
  tests need no setup. Wrap a call in `app.core.timing.collect()` to capture it.
- Inspect recorded jobs with `make timings` or
  `python -m scripts.job_timings --job <id>`; `--json` emits the raw payload.
  Durations are inclusive, so nested timers overlap by design.
- `jobs.timings` is pruned separately from job history: `make prune-timings
  ARGS="--days 30"` clears the payload on finished jobs older than the cutoff
  (`--dry-run` first if unsure). Schedule it weekly; job status/error/timings
  otherwise stay for debugging.
- Useful SQL:
  ```sql
  SELECT id, kind, status,
         (timings->'durations_s'->>'stage.analysis')::float AS analysis_s
  FROM jobs
  WHERE timings IS NOT NULL
  ORDER BY id DESC
  LIMIT 10;
  ```

## Part B — API (`api/`)
FastAPI app `app.api.main:app`; routers per resource; OpenAPI served at `/openapi.json` (frontend generates TS types from it). CORS allow `FRONTEND_ORIGIN`. All responses pydantic models in `api/schemas.py`. Prefix `/api`.

| Method & path | Request | Response |
|---|---|---|
| `POST /users/{username}/sync` | `{max_games?: int=50, months?: int=3, time_classes?: [str]}` | `{job_id}` (202) |
| `GET /jobs/{job_id}` | | `{id, status, stage, progress, error?, finished_at?}` |
| `GET /users/{username}/games` | `?limit&cursor&time_class&result` | `{items: GameSummary[], next_cursor}`; GameSummary: id, url, end_time, time_class, user_color, opponent, ratings, result, accuracy_user, blunders_user, opening_name |
| `GET /games/{id}` | | `GameDetail`: game fields + `moves[]` (ply, san, uci, fen_after, eval (white POV cp/mate), win_before/after for user POV, classification, phase, clock_ms_after, tags[], best_uci, best_san) |
| `GET /users/{username}/skills` | `?scope=all` | `{scope, computed_at, window_games, dimensions: SkillDimensionScore[]}` |
| `GET /users/{username}/weaknesses` | `?scope=all` | `{scope, items: WeaknessItem[]}` |
| `GET /users/{username}/mistakes` | `?scope=all&weakness=<key>&sort=worst|recent&limit=20` | `{scope, sort, total, items: MistakeExample[]}`; each item carries `game_id`, `ply`, `san`, `best_san`, `classification`, `win_loss`, tags, `weakness_key`, opening/date/opponent/result and an optional linked `scenario_id` |
| `GET /users/{username}/summary` | | Coach profile summary (plan 06 `explain_profile`) |
| `POST /users/{username}/scenarios/generate` | `{count?: 20, focus_tags?: [str]}` | `{created: int}` |
| `GET /users/{username}/scenarios/queue` | `?limit=10` | `Scenario[]` (no solution fields: omit `solution_pv_uci` and `accepted_moves`; return `hint` level counts only) |
| `GET /scenarios/{id}` | | `Scenario` (public fields) |
| `POST /scenarios/{id}/attempts` | `{moves_uci: [str], time_ms: int, reveal?: bool}` | `AttemptResult` (see plan 05); persists attempt + SRS update |
| `GET /scenarios/{id}/hint` | `?level=1|2` | `{hint: str}` |
| `GET /moves/{move_id}/explanation` | | `CoachExplanation {headline, what_happened, what_was_better, lesson, used_fallback}` |
| `GET /api/health` (also `/health` for probes) | | `{status, db, stockfish}` |

Semantics:
- `{username}` lowercased; unknown-but-never-synced user → 404 with `code="user_not_synced"` so UI can prompt a sync.
- Error format: `{type, title, status, detail, code}`.
- Pagination: opaque cursor (base64 of `end_time,id`).
- Scenario endpoints must **not leak solutions** until `done` or `reveal=true`.
- Mistake review reads stored engine output and detector tags only; it never reevaluates a position. `sort=worst` orders by stored win% lost, `sort=recent` by game end time.
- Add `ETag`/`Cache-Control: no-store` for job polling; skills/weaknesses may be cached for 60 s.
- No auth in MVP, but put all user-scoped routes behind a dependency `get_user(username)` so auth can be added later. Simple per-IP rate limiting (e.g. `slowapi`): sync endpoint 5/hour.

## Part C — Contract tests
- Generate OpenAPI schema snapshot test (`tests/test_openapi_snapshot.py`) so changes are intentional.
- Provide `backend/scripts/seed_demo.py` that inserts a realistic demo user (synthetic games/moves/tags/scenarios) so frontend dev and demos don't need Stockfish or network.

## Acceptance criteria
- With all stages stubbed, `POST sync` → worker processes → `GET job` shows monotonically increasing progress ending `done`.
- Two concurrent claims never process the same job (test with threads).
- Killing the worker mid-job leads to requeue after timeout.
- Every endpoint above returns schema-valid JSON on the demo seed data.
- Scenario endpoints never include `solution_pv_uci`/`accepted_moves` before completion.

## Tests
- `pytest` + `httpx.AsyncClient` against the app with a test DB; module `run()` functions monkeypatched.
- Job queue concurrency test.
- OpenAPI snapshot test.
