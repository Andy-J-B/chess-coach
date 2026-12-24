# Agent onboarding — Chess Helper

This file is the fastest way to get productive in this repository. Read it, then
`docs/00-overview-and-contracts.md`, `docs/architecture.md` and the plan doc for
the area you are changing.

## 1. What this project is

Chess Helper ingests a Chess.com player's recent games, analyses them with
Stockfish, finds recurring mistake patterns, scores skill dimensions, generates
interactive drills and writes grounded coaching text.

The non-negotiable rule:

> **Engine evaluations, move classifications, tactical tags, scenario solutions
> and scores are deterministic code. The LLM only rewrites verified facts into
> prose. It never invents moves, evaluations or tactics.**

If a change would let the model produce a move, eval, tag or score, it is wrong.

## 2. Repository map

```text
backend/                  Python 3.12, FastAPI, SQLAlchemy 2, Stockfish
  app/core/               config, shared types, errors, chess/win% helpers
  app/db/                 SQLAlchemy models, session, repositories
  app/ingestion/          Chess.com PubAPI client + PGN/clock replay
  app/analysis/           engine pool, FEN eval cache, per-move analysis, stats
  app/tagging/            detectors, tagger, opening/endgame helpers, weaknesses
  app/scoring/            five skill dimensions, baselines, trends, confidence
  app/scenarios/          engine-validated drills + Leitner SRS + attempt grading
  app/coach/              facts, prompts, strict validator, templates, cache
  app/auth/               accounts, sessions, password hashing (planned, plan 11)
  app/jobs/               DB-backed job queue, worker, sync pipeline
  app/api/                FastAPI routers, schemas, fallbacks
  alembic/                migrations (0001–0005 now; 0006–0008 planned)
  scripts/                seed_demo, build_scoring_baselines, update_openapi_snapshot
  tests/                  unit + integration + engine tests, fixtures
frontend/                 React 18 + Vite + TypeScript
  src/api/                openapi-fetch client + generated schema
  src/pages/              home, dashboard, game review, drills, auth (planned)
  src/components/         board, charts, move list, badges, layout
  src/mocks/              MSW handlers/data for tests and mock mode
  e2e/                    Playwright smoke against the mocked frontend
docs/                     authoritative plans 00–09 + 11–14 + architecture + references
progress/                 one build note per finished plan
```

## 3. Runtime and environment

- Python **3.12**; backend virtualenv at `backend/.venv`.
- Node **20**; frontend dependencies in `frontend/node_modules`.
- PostgreSQL via Docker Compose, exposed on host port **5433**.
- Stockfish is optional for most tests. Default path is
  `/opt/homebrew/bin/stockfish` in `.env.example`.
- Backend settings load `.env` from `backend/.env` and the repo root `.env`.
  Both are gitignored.

Typical setup:

```bash
cp .env.example .env
make install          # backend/.venv + editable install
make up               # postgres:16 on localhost:5433
make migrate          # alembic upgrade head
make seed-demo        # demo user "demo" with 10 games, tags, skills, drills
make api              # http://localhost:8000/docs
make worker           # background job worker (second terminal)
make frontend-install
make frontend-dev     # http://localhost:5173
```

`make api` only enqueues sync jobs; `make worker` is the process that runs
ingestion, analysis and scoring. A sync that stays on "Queued" means no worker
is running. Run `make` targets from the repository root; there is no Makefile
in `backend/` or `frontend/`.

Key environment variables (see `.env.example`):

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | SQLAlchemy URL; default points at Compose Postgres on 5433 |
| `STOCKFISH_PATH` / `ENGINE_*` | engine binary, depth, threads, hash, pool size |
| `OPENROUTER_API_KEY` / `COACH_MODEL` | coach LLM via OpenRouter (plan 13); empty key means template fallback. `COACH_MODEL` must be an OpenRouter slug such as `anthropic/claude-haiku-5.5`. `ANTHROPIC_API_KEY` remains a compatibility fallback |
| `CHESSCOM_USER_AGENT` | required descriptive User-Agent for Chess.com |
| `VITE_API_URL` / `VITE_USE_MOCKS` | frontend API base and MSW mock mode |

Useful checks:

```bash
make test             # non-engine pytest; needs PostgreSQL
make test-engine      # Stockfish-marked tests
make lint             # ruff check + format check + mypy
make frontend-check   # gen API types, format, lint, typecheck, Vitest
make frontend-build
make frontend-e2e     # Playwright smoke (MSW, no backend needed)
```

`backend/tests/conftest.py` creates the `chess_test` database automatically from
`TEST_DATABASE_URL` or the configured database URL. Each DB test runs in a
transaction that is rolled back.

## 4. Build history and plan docs

The implementation follows the build order in `docs/00`:

| Plan | Area | Code | Progress note |
|---|---|---|---|
| 09 | infra, schema, quality | `app/core`, `app/db`, alembic, Docker, CI | — (predates progress notes) |
| 01 | ingestion | `app/ingestion` | `progress/01-ingestion.md` |
| 02 | engine analysis | `app/analysis` | `progress/02-engine-analysis.md` |
| 03 | tagging/weakness | `app/tagging` | `progress/03-tagging-weakness.md` |
| 07 | API/jobs | `app/api`, `app/jobs` | `progress/07-backend-api-and-jobs.md` |
| 08 | frontend | `frontend` | `progress/08-frontend.md` |
| 04 | skill scoring | `app/scoring` | `progress/04-skill-scoring.md` |
| 05 | scenarios | `app/scenarios` | `progress/05-scenario-generator.md` |
| 06 | coach | `app/coach` | `progress/06-coach-explainer.md` |
| D | integration/tuning | e2e test, CI, bundle split | `progress/10-integration-and-tuning.md` |
| 11 | accounts/auth/sessions | `app/auth` (planned), `accounts`, `user_sessions` | `docs/11-accounts-and-auth.md` |
| 12 | incremental sync/coverage/focus | `app/ingestion`, `app/jobs`, sync status API | `docs/12-sync-lifecycle-and-coverage.md` |
| 13 | OpenRouter coach provider (other providers planned) | `app/coach/client.py` | `docs/13-llm-provider-abstraction.md`, `progress/13-openrouter-provider.md` |
| 14 | drill feedback/"why" explanations | `app/scenarios`, `DrillsPage` | `docs/14-drill-feedback-and-explanations.md` |
| 18 | openings trainer | `app/openings`, `OpeningsPage` | `progress/18-openings-trainer.md` |
| 19 | approximate-strength AI opponent | `app/analysis/opponent.py`, `PlayPage` | `docs/19-rated-ai-opponent.md` |

Plan docs are authoritative over this file. If they disagree, follow the plan
doc and update this onboarding note.

## 5. Data flow and status transitions

1. `ingest_recent` fetches monthly archives, parses PGN/clock comments and
   upserts `users`, `games`, `moves`. New games get `ingest_status="ingested"`.
2. `analysis.move_analyzer.run` evaluates every position with MultiPV=2, caches
   results in `position_evals`, writes move metrics and then `game_stats`.
   Status becomes `"analyzed"`.
3. `tagging.tagger.tag_game` adds `move_tags` and `time_trouble_entered_ply`,
   then sets status `"tagged"`.
4. `tagging.weakness.run` persists ranked `weakness_profiles` per scope.
5. `scoring.service.run` persists `skill_scores` per scope (`all`, time class).
6. `scenarios.generator.generate` validates drafts with the engine and persists
   `scenarios`.
7. `coach.service` explains moves/profiles on demand, caching
   `coach_explanations`.

The `sync_user` job orchestration is in `app/jobs/pipeline.py`. Each stage is
idempotent and safe to re-run. A single game failure becomes a warning; an
infrastructure failure fails the job.

## 6. Domain invariants and easy-to-miss details

### Evaluation and win% conventions

- `Move.eval_before_cp`, `eval_after_cp`, `eval_before_mate`, `eval_after_mate`
  and `second_best_cp` are **White POV**.
- `Move.win_before`, `win_after`, `win_loss` are **mover POV**.
- `GameStats.opening_eval_ply20_user_pov` is **already user POV**; negate it when
  flipping to the opponent perspective.
- Helpers live in `app/core/winprob.py` (`win_pct`, `win_pct_from_score`,
  `move_accuracy`, `classify`, `mate_to_cp`).
- Mate scores are flattened to ±10000cp by `mate_to_cp`; do not special-case
  mate numerically unless the helper says so.

### Analysis

- Engine pool is a `ThreadPoolExecutor`, one `SimpleEngine` per worker thread.
  `ProcessPoolExecutor` hung on macOS; do not switch without testing.
- `EvalCache` keys on `(fen_key, engine_version, depth, multipv)`.
- Deeper cached depths are only reused when `allow_deeper_cache` is enabled.
- Terminal positions are synthesised by the cache.

### Tagging and weakness

- Tag roles are exactly `mistake_cause`, `missed_opportunity`, `context`.
- `hung_piece`, `trapped_piece`, `allowed_tactic` and `missed_tactic` detectors
  inspect `board_before` and require the PV to capture/convert.
- Skewer excludes a king behind the first piece (that is a pin).
- `between_squares` should use `chess.between`/python-chess helpers, not manual
  square math.
- Missed mate is limited to mate-in-≤6; `blundered_mate` only fires when mate was
  not already present.

### Scoring

- `app/scoring/baselines.json` is approximate, generated by
  `scripts/build_scoring_baselines.py`, and marked `estimated: true`.
- `mapping.ANCHORS` are monotonic; a better raw value must never lower a score.
- Missing metrics drop out and weights renormalise; never emit NaN or a fake 0.
- Opponent-relative baselines use `flip_window` and only replace the static table
  when sample thresholds are met (`≥100` opponent moves for tactics, `≥10`
  games for other dimensions).
- `time_management` is omitted for the `daily` scope and has no opponent-relative
  baseline in the MVP.
- Trend is current window minus the previous window of the same size.

### Scenarios

- `accepted_moves` are root moves within **3 win%** of the best.
- A draft is rejected when the best move is < **10 win%** better than the played
  move, when >3 moves are accepted for tactic goals, or when a non-conversion
  position is already beyond ±800cp.
- `solution_pv_uci` is trimmed to 8 plies and replayed for legality.
- `moves_uci` in attempts contains the **user's moves only**; opponent replies
  are returned as `next_opponent_move`.
- Alternative accepted first moves end the drill because the stored PV is for
  the rank-1 branch.
- SRS is Leitner boxes 1–5 with intervals `[0, 1, 3, 7, 21]` days.

### Coach

- Facts builders are the only place SAN/POV conversion happens.
- The validator rejects unknown SAN, win% mismatches >1.5 points, cp/pawn
  numbers that do not match facts, invented motifs and unknown `drill_tag`s.
- Cache key = `sha256(facts + PROMPT_VERSION + provider:model)`.
- `coach_explanations` stores both `provider` and `model` for audit; template
  rows use `provider="template"`, `model="template"`.
- Template results are cached under model `"template"`, so adding an API key
  later does not return stale fallback text.
- No API key or invalid output must still return a coherent template response.
- Only user moves classified `inaccuracy`, `mistake` or `blunder` are
  explainable.

### API and jobs

- All routes are under `/api`; the only exception is the `/health` alias for
  container/probe checks (the OpenAPI contract uses `/api/health`).
- Errors are RFC 7807-style JSON via `AppError` subclasses.
- The job queue uses `FOR UPDATE SKIP LOCKED`; `sync_user` is single-flight per
  user.
- Staleness is heartbeat-based: `update_progress` bumps `jobs.heartbeat_at`, and
  `JOB_STALE_TIMEOUT_S` only requeues jobs that have stopped reporting for that
  long. Do not start a second worker just to "unstick" a long analysis — it can
  no longer steal a job that is still heartbeating.
- Every worker run persists `jobs.timings` and logs a `job_timing {...}` line.
  Use `make timings ARGS="--job <id>"` before optimising a slow sync; `stage.*`
  covers the pipeline, `analysis.engine` vs `analysis.cache_*` separates
  Stockfish from Postgres, and `scenario.*` covers drill validation.
- `make bench-engine` measures depth/MultiPV cost and engine-pool scaling. Keep
  `ENGINE_THREADS=1` per engine and raise `ENGINE_POOL_SIZE` for throughput;
  multi-threaded Stockfish search is non-deterministic.
- `make prune-timings ARGS="--days 30"` clears old timing payloads without
  deleting job history; schedule it if `jobs.timings` grows.
- `app/api/fallbacks.py` exists so the API still works if an optional module is
  missing. Keep fallback paths working when refactoring.
- `backend/tests/fixtures/openapi.json` is a committed snapshot. After changing
  request/response schemas run:

  ```bash
  cd backend && .venv/bin/python -m scripts.update_openapi_snapshot
  cd frontend && npm run gen:api
  ```

### Frontend

- `src/api/schema.d.ts` is generated from the OpenAPI snapshot; do not edit it
  by hand.
- `src/api/client.ts` resolves `fetch` lazily on every request so MSW can patch
  `globalThis.fetch`. Keep that behaviour.
- Pages are lazy-loaded in `src/App.tsx`; page modules use named exports.
- MSW handlers match any origin (`*/api/...`) so tests and mock mode work
  without a backend.
- `VITE_USE_MOCKS=true` enables the browser worker; Playwright runs against the
  mocked app.
- Recharts needs the `ResizeObserver` stub in `src/test/setup.ts`; do not remove
  it.

## 7. Code conventions

- Backend is sync SQLAlchemy 2.0 + `psycopg`; async is used only for Chess.com
  HTTP ingestion.
- Use Pydantic models from `app/core/types.py` for API/domain contracts.
- Add new DB tables via Alembic; do not rely on `create_all`. The drift test
  (`tests/test_migrations.py`) fails if models and migrations disagree.
- Keep pure logic in small functions; tests can then avoid the DB/engine.
- Ruff line length is 100. Mypy is strict for `app/core app/db app/tagging
  app/api app/jobs app/scoring app/scenarios app/coach`.
- Frontend: TypeScript strict, Prettier, ESLint, Tailwind. Vitest + RTL for
  components; Playwright for the smoke flow.

## 8. Where to make common changes

| Task | Start here |
|---|---|
| Add/fix a Chess.com endpoint call | `app/ingestion/chesscom_client.py` |
| Change PGN/clock parsing | `app/ingestion/pgn_parser.py` |
| Add a tactical detector | `app/tagging/detectors/` + `tests/fixtures/tactics.yaml` |
| Change weakness ranking | `app/tagging/weakness.py` |
| Tune engine or cache | `app/core/config.py`, `app/analysis/*` |
| Change skill formulas | `app/scoring/dimensions.py`, `mapping.py` |
| Regenerate score baselines | `backend/scripts/build_scoring_baselines.py` |
| Change drill rules/SRS | `app/scenarios/validator.py`, `srs.py`, `generator.py` |
| Change coach facts/rules | `app/coach/facts.py`, `validator.py`, `prompts.py` |
| Add an API route | `app/api/routers/`, `app/api/schemas.py`; regenerate OpenAPI |
| Change job stages | `app/jobs/pipeline.py` |
| Add a frontend page | `frontend/src/pages/` + route in `App.tsx` |
| Change frontend API types | `openapi.json` → `npm run gen:api` → `client.ts` |

## 9. Testing strategy

- Unit tests should use scripted engine outputs / fake caches; no Stockfish.
- Mark tests that need PostgreSQL `@pytest.mark.integration`.
- Mark tests that need Stockfish `@pytest.mark.engine`.
- Docs require at least 5 positive and 5 negative FEN cases per tactical
  detector in `tests/fixtures/tactics.yaml`.
- Integration coverage highlights:
  - `test_api.py` — endpoint contracts and scenario/attempt flow.
  - `test_scoring_service.py` — contract shape, confidence, scopes.
  - `test_scenario_generator.py` — validation, de-dup, attempts, SRS.
  - `test_coach_service.py` — cached valid output, invalid→fallback, no-key.
  - `test_e2e_pipeline.py` — real ingest→analyse→tag→score→drill→coach.
- Always run `make lint` and the relevant test target before committing.

## 10. Current limitations / deliberate MVP choices

- No auth beyond a username lookup; no Lichess or other platforms.
- Static scoring baselines are rounded estimates, not population data.
- Coach profile validation is lighter than move validation.
- Rate limiters (sync and coach) are in-process, not shared across workers.
- Scenario alternative first moves end the drill instead of continuing with an
  engine-chosen reply.
- The demo seed contains curated skills/weaknesses/scenarios; a real sync
  replaces computed rows but does not delete curated drills.
- The LLM path is tested with fakes; live OpenRouter output quality is not part of
  CI.
- Reference repositories are pinned by commit SHA in `docs/REFERENCES.md` and
  are not vendored. Do not copy AGPL/GPL code.

## 11. Before you commit

1. Keep changes consistent with existing patterns and naming.
2. Add/update tests; prefer unit tests with fakes over engine tests.
3. Run the narrow tests, then `make lint` and `make test`; run `make test-engine`
   if you touched analysis, scenarios or the e2e path.
4. If a schema changed, regenerate `openapi.json` and frontend `schema.d.ts`.
5. Write or update a `progress/NN-<area>.md` note if you completed a planned
   feature.
6. Commit one coherent feature/plan at a time. The history should stay readable.

## 12. Good first checks for a new agent

```bash
git status
git log --oneline -10
ls progress
make test
make lint
```

Then open `docs/00-overview-and-contracts.md` and the plan for the area you were
asked to change. If the task is ambiguous, ask before changing deterministic
thresholds or schema.
