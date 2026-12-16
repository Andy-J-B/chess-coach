# Plan 07 follow-up — Job timing instrumentation — DONE

**Status:** Every worker run now records a structured timing breakdown in
`jobs.timings` and logs it as a single `job_timing {...}` JSON line.

## What changed

- `app/core/timing.py`
  - Context-local `Timings` collector with `timed()`, `incr()` and `set_meta()`.
  - Both are no-ops without a collector, so library code and unit tests need no
    setup.
- `app/db/models.py` + `alembic/versions/0004_job_timings.py`
  - Added `jobs.timings JSONB NULL`.
- `app/jobs/worker.py`
  - Wraps claim/run/complete/fail in a collector, persists `jobs.timings`, and
    logs the summary.
  - Records queue wait and the active engine settings in `meta`.
- `app/jobs/pipeline.py`
  - `stage.ingest`, `stage.analysis`, `stage.tagging`, `stage.scoring` and
    `stage.scenarios`, plus `db.commit`.
- `app/analysis/`
  - `analysis.game`, `analysis.eval_cache`, `analysis.apply_moves`,
    `analysis.game_stats`, `analysis.load_moves`, `analysis.load_games`,
    `analysis.engine_version`, `analysis.engine_close`.
  - `analysis.cache_load`, `analysis.engine`, `analysis.cache_store` split each
    game between Postgres and Stockfish; counts include cache hits/misses and
    engine positions.
  - `engine.batch` measures the actual thread-pool call.
- `app/ingestion/`
  - `ingest.list_archives`, `ingest.fetch_month`, `ingest.game`,
    `ingest.parse_game`, `ingest.upsert_game`, `ingest.check_moves`,
    `ingest.insert_moves`; `chesscom.request`/`chesscom.retries` separate network
    time from parsing and DB work.
- `app/tagging/`, `app/scoring/`, `app/scenarios/`
  - `tagging.game`, `tagging.weakness`, `tagging.tags`, `weakness.scopes`.
  - `scoring.compute`, `scoring.persist`, `scoring.scopes`.
  - `scenario.load_profile`, `scenario.candidate_moves`, `scenario.drafts`,
    `scenario.engine_init`, `scenario.load_existing`, `scenario.validate`,
    `scenario.persist`, `scenario.created/rejected/duplicates`, and the
    `scenario.cache_*`/`scenario.engine` split for drill validation.

## How to use it

```bash
make timings                      # last 5 jobs
make timings ARGS="--job 10"      # one job
make timings ARGS="--job 10 --json"
```

`stage.*` timers are inclusive; nested timers overlap by design. Use
`analysis.engine` vs `analysis.cache_load`/`cache_store` to tell Stockfish apart
from Postgres, and `scenario.engine` for the deeper drill-validation pass.

## Tests

- `tests/unit/test_timing.py` — recording, nesting and JSON summary.
- `tests/unit/test_eval_cache.py` — cache/engine/store counters.
- `tests/integration/test_jobs.py` — stage timings and worker persistence.
- `tests/test_migrations.py` — model/migration drift still passes.

## What the first real run showed

Recorded on a local 200-game backfill: analysis was ~95% of wall time, the
worker Python process used ~1% CPU, two Stockfish processes were saturated, and
`position_evals` throughput was ~119 evals/min. Ingestion was seconds. Scenario
validation is the other phase to watch because it uses a separate depth-18/MultiPV-3
cache namespace.
