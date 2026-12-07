# Plan 07 — Backend API & job orchestration — DONE

**Status:** complete. The REST surface from docs/07 is live at `app.api.main:app`,
the PostgreSQL job queue and worker loop are implemented, and the sync pipeline
runs plans 01–03 end to end with graceful stubs for 04–06.

## What was built

### Job system (`app/jobs/`)
- `queue.py` — `enqueue`, `enqueue_single_flight`, `claim_next`,
  `update_progress`, `complete`, `fail`, `requeue_stale`.
  - Claims use `SELECT ... FOR UPDATE SKIP LOCKED` ordered by `created_at,id`.
  - Stale `running` jobs are requeued after `JOB_STALE_TIMEOUT_S`; a job that
    already has `JOB_MAX_ATTEMPTS` is failed with a timeout error.
  - Single-flight reuses a queued/running job of the same `(user, kind)`.
- `pipeline.py` — `sync_user`, `reanalyze_game`, `generate_scenarios`.
  - `sync_user`: ingest (0–15%) → analysis (15–70%) → tagging + weakness
    aggregation (70–80%) → optional scoring (80–90%) → optional scenario
    generation (90–99%). Each stage commits so polling sees progress.
  - Per-game failures are appended as warnings (stored as a JSON list in
    `jobs.error`); missing plan 04/05 modules are warnings, not failures.
  - Unknown job kinds raise, so the worker records a failed job.
- `worker.py` — `python -m app.jobs.worker`, 1 s poll, `SIGTERM`/`SIGINT`
  graceful stop, stale-job recovery on every pass.

### API (`app/api/`)
FastAPI app at `/api`, CORS for `FRONTEND_ORIGIN`, problem-JSON errors
(`{type,title,status,detail,code}`), OpenAPI at `/openapi.json`.

Endpoints implemented exactly as documented: sync, job polling, paginated games,
game detail with moves/tags/best SAN, skills, weaknesses, profile summary,
scenario generation/queue/detail/hint/attempts, move explanation and health.

Details worth noting:
- Opaque base64 `end_time|id` cursors with tuple comparison pagination
  (`?limit&cursor&time_class&result`).
- `/jobs/{id}` sets `Cache-Control: no-store` and a content ETag; matching
  `If-None-Match` returns 304. Skills/weaknesses use `max-age=60`.
- Scenario public models never include `accepted_moves`/`solution_pv_uci`;
  attempt responses only expose the solution when correct or `reveal=true`.
- `SyncRateLimiter` is an in-process per-IP 5/hour limiter on sync.
- Unknown/never-synced users return `404 user_not_synced`; other missing rows
  return `404 not_found`.
- `GET /health` checks the DB (`select 1`) and asks Stockfish for `uciok`.

### Deterministic fallbacks
`api/fallbacks.py` keeps the contract usable until plans 04/05/06 land:
simple SRS boxes for attempts, template move explanations and a weakness-based
profile summary (`used_fallback=true`). Campaign modules are imported lazily and
take over automatically when present (`app.scoring.service`,
`app.scenarios.service/generator`, `app.coach.explainer`).

## Tests / fixtures
- `tests/integration/test_api.py` — 13 HTTP contract tests over an ASGI client
  bound to the rolled-back test DB: health, single-flight sync + job ETag,
  problem JSON, cursor pagination/filtering, game serialisation, skills,
  weaknesses, summary, scenario privacy/attempt/SRS, validation, fallback
  explanations.
- `tests/integration/test_jobs.py` — 9 tests: concurrent claims never
  double-process, stale requeue/exhaustion, stubbed sync pipeline ordering,
  missing-username failure, unknown kind, `fail`, single-flight enqueue,
  FIFO claim order, and a full `worker.run_once` sync job ending `done` with
  monotonic progress.
- `tests/fixtures/openapi.json` + `scripts/update_openapi_snapshot.py` — OpenAPI
  snapshot test so contract drift is intentional.
- `tests/conftest.py` — `api` fixture wires the app to a savepoint session so
  fixtures and request handlers share uncommitted test data.

## Quality
- `ruff check` / `ruff format --check` cover `app`, `tests`, `scripts`.
- `mypy` now covers `app/core`, `app/db`, `app/tagging`, `app/api`, `app/jobs`
  and the imported analysis/ingestion modules (all clean).
- Full non-engine suite: `160 passed, 3 deselected`.
- Demo-seed smoke test hit every read endpoint (games/detail/move explanation,
  skills, weaknesses, summary, scenario queue/detail/hint) with 200s and no
  solution leakage.

## Things to note / limitations
- The rate limiter is per process; multiple workers have independent counters.
  A shared store is only needed when the API is scaled horizontally.
- `sync_user` uses `asyncio.run` inside the sync worker, which is fine for the
  single-job worker process; do not call the pipeline from an active event loop.
- Scenario queue ordering uses latest attempt `due_at` in Python (bounded
  over-fetch), not a SQL window query; fine for MVP volumes.
- Provider-specific stage functions are discovered by module import, so a
  rename in plans 04–06 is a silent warning rather than a startup error by
  design.
- No auth: user routes are already behind `require_user` so adding auth means
  swapping that dependency.
- OpenAPI snapshot must be regenerated intentionally with the script when any
  schema changes.

## Further features / ideas
- Move rate limiting to Redis/Postgres when running more than one API process.
- Add `Retry-After` and richer 429 problem details.
- Add a `?since=` filter and cursor indexes once game volume grows.
- Expose job warnings structured in the API instead of a JSON-encoded string.
- Add request IDs to problem responses and structured access logs.
- Add a small `/metrics` endpoint (queue depth, job latency, engine errors).
- Use `ETag`/`If-None-Match` on skills/weaknesses as well as short TTLs.
- Add end-to-end Playwright/API smoke once the frontend exists.
