# 09 — Infrastructure, Database Schema, CI & Test Fixtures

**Depends on:** 00
**Owns:** repo scaffolding, `docker-compose.yml`, `backend/alembic/`, `backend/app/db/`, `backend/app/core/config.py`, CI, shared test fixtures
**Blocks:** nearly everything — do this **first** (Phase A), and finish the schema within the first day so other agents can proceed.

## Tasks

### 9.1 Repo & tooling
- Create the layout from 00 §3; `backend/pyproject.toml` (deps: fastapi, uvicorn, pydantic-settings, sqlalchemy[asyncio]/psycopg, alembic, httpx, python-chess, anthropic, slowapi, orjson; dev: pytest, pytest-asyncio, respx, hypothesis, ruff, mypy, factory-boy). Lock file committed.
- `ruff` + `mypy --strict` for `app/core` and `app/db`; pre-commit config.
- `Makefile`: `make up`, `make migrate`, `make test`, `make test-engine`, `make lint`, `make seed-demo`, `make worker`.

### 9.2 Config (`core/config.py`)
`pydantic-settings` `Settings` with env vars:
`DATABASE_URL, STOCKFISH_PATH, ENGINE_DEPTH=16, ENGINE_THREADS=1, ENGINE_HASH_MB=128, ENGINE_POOL_SIZE=min(4, cpu_count/2), SYNC_MAX_ANALYSIS_GAMES=100, CHESSCOM_USER_AGENT, OPENROUTER_API_KEY (optional), OPENROUTER_BASE_URL, OPENROUTER_SITE_URL, OPENROUTER_APP_NAME, COACH_MODEL (OpenRouter slug), COACH_MAX_CALLS_PER_HOUR=30, FRONTEND_ORIGIN, LOG_LEVEL`. `ANTHROPIC_API_KEY` remains a compatibility fallback.
Plus tunable analysis constants (classification thresholds, phase thresholds, time-trouble thresholds) grouped in nested `AnalysisConfig`. `.env.example` committed.

### 9.3 Database (`db/`)
- SQLAlchemy 2.0 declarative models implementing 00 §5 **exactly** (names, types, uniques). Add indexes: `moves(game_id, ply)`, `moves(is_user_move, classification)`, `move_tags(tag)`, `move_tags(move_id)`, `games(user_id, end_time DESC)`, `position_evals(fen_key)`, `scenarios(user_id)`, `scenario_attempts(scenario_id, attempted_at)`, `jobs(status, created_at)`.
- Alembic migration `0001_initial` + an autogenerate drift test (CI fails if models and migrations differ).
- `session.py`: session factory (sync SQLAlchemy sessions are fine for MVP; API uses a thread-pool dependency), test helpers.
- Small repository helpers (`get_or_create_user`, `upsert_game`, bulk insert helpers). Other modules own their own query code.
- Extra table requested by plan 01: `archive_cache(user_id, archive_url, etag, fetched_at, UNIQUE(user_id, archive_url))` — add to 00 §5 and migration.

### 9.4 Docker & local dev
- `backend/Dockerfile`: python:3.12-slim + Stockfish (install from apt `stockfish` or download a pinned release by checksum); non-root user; healthcheck.
- `docker-compose.yml`: services `db` (postgres:16, volume), `api` (uvicorn, reload in dev), `worker` (`python -m app.jobs.worker`), `frontend` (vite dev). Test DB service/profile.
- `GET /api/health` (also `/health` for probes) reports Stockfish availability (calls `stockfish` with `uci` once at startup).

### 9.5 CI (GitHub Actions)
Jobs: `lint` (ruff, mypy, eslint, tsc), `backend-unit` (no engine, with Postgres service), `backend-engine` (installs stockfish; marked tests), `frontend-unit`, `e2e-smoke` (Playwright with mocks), `migrations-drift`. Cache pip/npm. Required on PRs.

### 9.6 Shared test fixtures (`backend/tests/fixtures/`)
- `chesscom/`: recorded JSON for archives + 2 months (≥ 30 games total) of a **public** test account or synthesized-but-realistic games; include a variety (blitz with increment, rapid, daily, timeout loss, resignation, checkmate).
- `games/*.pgn`: 6 small PGNs with clocks, including: one with a hung queen, one missed fork, one lost-won endgame, one time-trouble blunder.
- `analyzed/*.json`: pre-analyzed move rows (evals, best PV, classification) for those games so plans 03–06 can test **without Stockfish**.
- `tactics.yaml`: FEN/PV/expected motif cases for plan 03.
- Factory-boy factories for all models; `conftest.py` with DB fixture (transaction rollback per test).
- `seed_demo.py` (shared with plan 07) building a realistic demo dataset.

### 9.7 Observability & ops (lightweight)
Structured logging (JSON) with `job_id`/`user` context; timing log per pipeline stage; simple counters (engine calls, cache hits/misses, LLM calls/fallbacks) exposed at `/metrics` (Prometheus text) — optional.

### 9.8 Docs
`README.md` (quickstart: `cp .env.example .env && make up && make migrate && make seed-demo`), `docs/architecture.md` (diagram from the proposal + pipeline), `docs/plans/` (these files). Short `CONTRIBUTING.md` explaining module ownership and the "deterministic core / LLM only explains" rule.

## Acceptance criteria
- Fresh clone → `make up migrate seed-demo` works with only Docker installed; `/api/health` (or `/health`) OK; frontend (mock mode off) can read demo data via API (once 07 exists).
- `alembic upgrade head` on empty DB and `alembic downgrade base` both succeed; drift test passes.
- All fixtures load; factories produce valid rows; `make test` green.
- CI pipeline runs end-to-end on an empty PR.

## Tests
- Migration up/down test; schema ↔ models drift test.
- Settings validation tests (missing required env fails fast with clear message; optional LLM key okay).
