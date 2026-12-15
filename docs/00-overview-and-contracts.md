# 00 — Overview & Shared Contracts (READ FIRST)

Every other plan (01–09, 11–14) depends on this file. If a plan conflicts with this file, this file wins. Do not change anything in this file without updating all dependent plans. Plan 10 is the integration/tuning work recorded in `progress/10-integration-and-tuning.md`.

## 1. Product summary
Chess Helper ingests a user's recent Chess.com games, analyzes them deterministically with Stockfish, tags mistakes, benchmarks skills, generates personalized drills, and explains mistakes with an LLM that is only allowed to restate engine-verified facts.

**Hard rule:** Evaluation, move classification, tactical tagging, scenario solutions and scoring are deterministic code. The LLM never produces moves, evaluations or tags. It only turns structured facts into prose.

### 1.1 Plan map

| Plan | Area |
|---|---|
| 00 | Shared contracts (this file) |
| 01–09 | Core pipeline: ingestion, analysis, tagging, scoring, scenarios, coach, API/jobs, frontend, infra |
| 10 | Integration/tuning (progress note) |
| 11 | Accounts, authentication and sessions |
| 12 | Incremental sync, coverage and time-class focus |
| 13 | Configurable LLM providers (Anthropic, Gemini, OpenAI-compatible) |
| 14 | Drill feedback and grounded "why this move is bad" explanations |

## 2. Tech stack (fixed for MVP)
| Layer | Choice |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 + Alembic, httpx |
| Chess | `python-chess`, Stockfish 16+ binary (UCI) |
| DB | PostgreSQL 16 (also used as eval cache and job queue; **no Redis in MVP**) |
| Jobs | DB-backed queue (`jobs` table, `SELECT ... FOR UPDATE SKIP LOCKED`), one or more worker processes |
| LLM | OpenRouter via its OpenAI-compatible Chat Completions API (`OPENROUTER_API_KEY`, `COACH_MODEL` as an OpenRouter slug). `ANTHROPIC_API_KEY` remains a compatibility fallback; see plan 13 |
| Frontend | React 18 + Vite + TypeScript, `react-chessboard`, `chess.js`, TanStack Query, Recharts |
| Tooling | `uv` or `pip-tools`, `ruff`, `mypy`, `pytest`, `vitest`, Docker Compose |

## 3. Repo layout
```
chess-helper/
  docker-compose.yml
  backend/
    pyproject.toml
    alembic/
    app/
      core/        # config.py, types.py (shared pydantic models), chess_utils.py, winprob.py
      db/          # models.py, session.py, repositories
      ingestion/   # chesscom_client.py, pgn_parser.py, service.py
      analysis/    # engine_pool.py, eval_cache.py, move_analyzer.py, phases.py, game_stats.py
      tagging/     # detectors/*.py, tagger.py, openings.py, endgames.py, weakness.py
      scoring/     # dimensions.py, baselines.json, service.py
      scenarios/   # generator.py, validator.py, srs.py
      coach/       # facts.py, prompts.py, client.py, validator.py, templates.py
      jobs/        # queue.py, worker.py, pipeline.py
      api/         # main.py, routers/*.py, schemas.py
    tests/ (unit/, integration/, fixtures/)
  frontend/
    src/ (api/, pages/, components/, hooks/, mocks/)
  docs/plans/      # these plan files
```

## 4. Conventions (all modules)
- **FEN key:** `fen_key` = first 4 FEN fields (placement, side, castling, en-passant) — **drops move counters**. Use `core.chess_utils.fen_key(fen)`.
- **Eval convention:** stored evals are **White's point of view**. `eval_cp` is integer centipawns; if mate, `eval_mate` = signed plies-to-mate in White's POV (positive = White mates) and `eval_cp` is set to `±(10000 - abs(mate))` for ordering. Helper `to_mover_pov(eval, color)` lives in `core/winprob.py`.
- **Win probability** (Lichess formula): `win_pct(cp) = 50 + 50 * (2 / (1 + exp(-0.00368208 * cp)) - 1)`, clamp cp to ±1000 first. Always computed from the mover's POV.
- **Move accuracy** (Lichess formula): `acc = 103.1668 * exp(-0.04354 * (win_before - win_after)) - 3.1669`, clamp 0–100, where win values are the mover's POV and `win_after <= win_before` (if after > before, accuracy = 100).
- **Classification by win% loss** (mover POV): `best` (played engine top move), `excellent` (<2), `good` (<5), `inaccuracy` (<10), `mistake` (<20), `blunder` (≥20). Thresholds live in `core/config.py` so they are tunable.
- **Phases:** `opening | middlegame | endgame` from `analysis/phases.py` (see plan 02).
- **Colors:** `"white" | "black"`. **Ply:** 1-based; ply 1 = White's first move.
- **Time:** all clock values in integer milliseconds.
- **IDs:** integer PKs internally; Chess.com `uuid` is the external game key.
- **Engine config:** depth 16 default, `MultiPV=2` for all positions, env-tunable (`ENGINE_DEPTH`, `ENGINE_THREADS`, `ENGINE_HASH_MB`, `ENGINE_POOL_SIZE`).
- **Errors:** raise typed exceptions from `core/errors.py`; API maps them to RFC 7807-style JSON.
- **Idempotency:** every pipeline stage must be safe to re-run (upserts, no duplicates).
- **Licensing:** do NOT copy code from AGPL repos (e.g. lichess-puzzler). Reimplement ideas from scratch.

## 5. Database schema (authoritative)
Alembic migration `0001_initial` is owned by plan 09; each module's repository code is owned by that module's plan. All timestamps `timestamptz`.

```
users(id, chesscom_username UNIQUE lowercased, created_at, last_synced_at)

games(id, user_id FK, chesscom_uuid UNIQUE, url, pgn TEXT, time_control TEXT, time_class TEXT,
      rated BOOL, rules TEXT, end_time TIMESTAMPTZ, user_color TEXT,
      white_username, black_username, white_rating INT, black_rating INT,
      result_white TEXT, result_black TEXT, user_result TEXT /* win|loss|draw */,
      termination TEXT, eco TEXT NULL, opening_name TEXT NULL,
      ingest_status TEXT /* ingested|analyzed|tagged */, analysis_depth INT NULL)

moves(id, game_id FK, ply INT, color TEXT, san TEXT, uci TEXT,
      fen_before TEXT, fen_after TEXT, clock_ms_after INT NULL, time_spent_ms INT NULL,
      -- filled by plan 02:
      eval_before_cp INT NULL, eval_before_mate INT NULL,
      eval_after_cp INT NULL, eval_after_mate INT NULL,
      best_uci TEXT NULL, best_pv_uci JSONB NULL, second_best_cp INT NULL,
      win_before REAL NULL, win_after REAL NULL, win_loss REAL NULL, accuracy REAL NULL,
      classification TEXT NULL, phase TEXT NULL, is_user_move BOOL,
      UNIQUE(game_id, ply))

position_evals(id, fen_key TEXT, engine_version TEXT, depth INT, multipv INT,
               lines JSONB /* [{rank, cp, mate, pv_uci:[...]}] , White POV */,
               created_at, UNIQUE(fen_key, engine_version, depth, multipv))

move_tags(id, move_id FK, tag TEXT, role TEXT /* "mistake_cause" | "missed_opportunity" | "context" */,
          details JSONB, UNIQUE(move_id, tag, role))

game_stats(game_id PK/FK, acpl_white, acpl_black, accuracy_white, accuracy_black,
           blunders_user INT, mistakes_user INT, inaccuracies_user INT,
           opening_eval_ply20_user_pov INT NULL, time_trouble_entered_ply INT NULL,
           final_phase TEXT, endgame_type TEXT NULL)

weakness_profiles(id, user_id FK, scope_key TEXT /* e.g. "all", "blitz" */, computed_at,
                  window_games INT, items JSONB /* list[WeaknessItem] see §6 */)

skill_scores(id, user_id FK, scope_key TEXT, computed_at, window_games INT,
             dimensions JSONB /* list[SkillDimensionScore] see §6 */)

scenarios(id, user_id FK, fen TEXT, fen_key TEXT, side_to_move TEXT, scenario_type TEXT,
          goal TEXT, accepted_moves JSONB, solution_pv_uci JSONB, theme_tags JSONB,
          difficulty INT, source_game_id FK NULL, source_ply INT NULL, hint JSONB,
          created_at, UNIQUE(user_id, fen_key, scenario_type))

scenario_attempts(id, scenario_id FK, user_id FK, attempted_at, moves_uci JSONB,
                  correct BOOL, time_ms INT, box INT /* Leitner box after attempt */, due_at)

coach_explanations(id, cache_key TEXT UNIQUE, subject_type TEXT, subject_id INT,
                   facts JSONB, prompt_version TEXT, model TEXT, text JSONB, validated BOOL,
                   used_fallback BOOL, created_at)

archive_cache(id, user_id FK, archive_url TEXT, etag TEXT, fetched_at, UNIQUE(user_id, archive_url))

jobs(id, user_id FK NULL, kind TEXT, payload JSONB, status TEXT /* queued|running|done|failed */,
     progress REAL, stage TEXT NULL, error TEXT NULL, attempts INT, created_at, started_at, finished_at,
     locked_by TEXT NULL)
```

### 5.1 Planned schema additions (plans 11–14)

These are not in `0001_initial`; each plan owns its own Alembic revision.

```text
accounts(id PK, user_id FK users.id UNIQUE NULL, email TEXT UNIQUE, password_hash TEXT,
         display_name TEXT NULL, is_active BOOL, email_verified_at, last_login_at, created_at)

user_sessions(id PK, account_id FK accounts.id, token_hash TEXT UNIQUE, created_at,
              expires_at, revoked_at NULL, user_agent TEXT NULL, ip_hash TEXT NULL)

user_sync_state(user_id PK FK users.id, job_id FK jobs.id NULL, status TEXT, stage TEXT NULL,
                message TEXT NULL, progress REAL, started_at, finished_at, last_success_at,
                last_error TEXT NULL, new_games_last_sync INT, focus TEXT NULL,
                target_games INT NULL, history_complete BOOL, coverage JSONB NULL)

coach_explanations.provider TEXT NOT NULL DEFAULT 'legacy'   -- plan 13

scenarios.facts JSONB NULL                                   -- plan 14
```

Plan 12 also adds `games(user_id, time_class, end_time)` and
`moves(game_id, is_user_move)` indexes and optional per-month counts on
`archive_cache`. The authoritative details live in each plan file.

## 6. Shared Python types (`app/core/types.py`)
```python
class EvalScore(BaseModel):      # White POV
    cp: int
    mate: int | None = None

class EngineLine(BaseModel):
    rank: int
    score: EvalScore
    pv_uci: list[str]

class WeaknessItem(BaseModel):
    key: str                 # e.g. "tag:missed_fork", "opening:B12:black", "endgame:rook", "time:trouble"
    category: Literal["tactic","opening","endgame","time","conversion"]
    label: str               # human-readable
    occurrences: int
    sample_size: int         # denominator (games or moves)
    rate: float              # occurrences / sample_size
    avg_win_loss: float      # mean win% lost per occurrence
    severity: float          # rate * avg_win_loss, used for ranking
    example_move_ids: list[int]   # up to 10, worst first

class MistakeExample(BaseModel):
    move_id: int
    game_id: int
    ply: int
    san: str
    best_san: str | None
    classification: str | None
    win_loss: float | None
    phase: str | None
    tags: list[str]
    weakness_key: str | None      # WeaknessItem.key to filter by, if any
    opening_name: str | None
    time_class: str
    end_time: datetime
    opponent: str | None
    result: str
    game_url: str
    scenario_id: int | None       # linked drill, when the generator produced one

class SkillDimensionScore(BaseModel):
    key: Literal["tactics","opening","endgame","time_management","overall_accuracy"]
    score: float             # 0-100
    baseline_score: float | None   # expected for user's rating band
    delta_vs_baseline: float | None
    trend: float | None      # score - previous window score
    sample_size: int
    confidence: Literal["low","medium","high"]
    components: dict[str, float]   # raw metrics behind the score

class ScenarioGoal(str, Enum):
    FIND_BEST_MOVE="find_best_move"; WIN_MATERIAL="win_material"
    FORCE_MATE="force_mate"; CONVERT_ADVANTAGE="convert_advantage"; HOLD_POSITION="hold_position"

class Scenario(BaseModel):
    id: int | None
    fen: str
    side_to_move: Literal["white","black"]
    scenario_type: Literal["blunder_fix","missed_tactic","recurring_motif","endgame_drill","opening_repair"]
    goal: ScenarioGoal
    accepted_moves: list[str]       # UCI list acceptable as first move
    solution_pv_uci: list[str]      # user & forced replies alternate, starting with user's move
    theme_tags: list[str]
    difficulty: int                 # 1-5
    hint: dict                      # {"level1": str, "level2": str}
    source_game_id: int | None
    source_ply: int | None

class CoachFacts(BaseModel):   # input to LLM, see plan 06
    ...
```

## 7. Tag vocabulary (authoritative; plan 03 implements, others consume)
Tactical motifs (role `missed_opportunity` or `mistake_cause`): `fork`, `pin`, `skewer`, `discovered_attack`, `double_check`, `back_rank`, `mate_in_n`, `hanging_piece`, `trapped_piece`, `capture_free_material`.
Situation tags: `missed_tactic` (user missed engine's winning tactic), `allowed_tactic` (user's move permitted opponent tactic), `hung_piece`, `missed_mate`, `blundered_mate`, `time_trouble`, `opening_deviation`, `lost_won_position`, `failed_conversion`, `failed_to_hold`.
Details JSONB must include `{"motif": ..., "squares": [...], "pieces": [...]}` where applicable.

## 8. REST API contract (summary; full spec in plan 07)
```
POST /api/users/{username}/sync                -> {job_id}
GET  /api/jobs/{job_id}                        -> {status, stage, progress, error}
GET  /api/users/{username}/games               -> paginated GameSummary[]
GET  /api/games/{game_id}                      -> GameDetail (moves + evals + tags)
GET  /api/users/{username}/skills              -> SkillDimensionScore[]
GET  /api/users/{username}/weaknesses          -> WeaknessItem[]
GET  /api/users/{username}/mistakes            -> MistakeExample[] (scope/focus/sort)
POST /api/users/{username}/scenarios/generate  -> {created: int}
GET  /api/users/{username}/scenarios/queue     -> Scenario[]
GET  /api/scenarios/{id}
POST /api/scenarios/{id}/attempts              -> AttemptResult
GET  /api/moves/{move_id}/explanation          -> CoachExplanation
```

## 9. Pipeline (owned by plan 07 `jobs/pipeline.py`)
`sync` job: **ingest → analyze → tag → aggregate (weaknesses + game_stats) → score → generate scenarios**. Each stage is a function `run(user_id, game_ids) -> None` exposed by its module. Stages report progress to the job row.

## 10. Build order & parallelization
```
Phase A (parallel, no deps):   09 infra/schema   | 01 ingestion | 02 engine analysis | 08 frontend (against mocked API)
Phase B (needs A):             03 tagging+weakness | 07 API+jobs skeleton
Phase C (needs 02,03):         04 scoring | 05 scenarios | 06 coach
Phase D:                       integration, e2e, tuning
```
Each plan ends with **Acceptance Criteria** and **Tests**; an agent is done only when those pass.

## 11. Out of scope for MVP
User accounts/auth beyond a username lookup, Lichess/other platforms, multi-user scaling, mobile app, payment, real-time analysis during live games, opening repertoire builder, puzzle DB import (stretch in plan 05).
