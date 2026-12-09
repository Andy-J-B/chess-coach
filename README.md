# Chess Helper

A personalized chess analysis and training tool that ingests your recent Chess.com games, benchmarks your play across specific skill dimensions, identifies recurring mistake patterns, and generates tailored interactive board scenarios directly from your weaknesses.

---

## Core Objectives

1. **Automated Game Ingestion:** Fetch and parse recent games (including PGNs, clock timestamps, and metadata) from the Chess.com PubAPI.
2. **Deterministic Engine Analysis:** Evaluate games with Stockfish (`python-chess`), caching evaluations by FEN to avoid redundant computation.
3. **Skill-Based Ranking & Diagnostics:** Break down performance beyond raw rating—measuring tactical accuracy, opening stability, endgame conversion, and time-trouble resilience.
4. **Tailored Board Scenarios:** Generate interactive drills directly from positions where you blundered, missed an opponent's mistake, or struggled with recurring structural/tactical motifs.
5. **Grounded AI Coaching:** Provide natural-language explanations strictly anchored to Stockfish evaluation swings, principal variations, and detected tactical tags.

---

## Reference Repositories & Starting Points

Rather than building every component from scratch, you can inspect or fork these open-source repositories for specific layers of the stack:

### Chess.com PubAPI Wrappers & Ingestion

- **[`JeffreyWardman/chesscom`](https://github.com/JeffreyWardman/chesscom)** — Asynchronous Python wrapper for the Chess.com Published Data API (player profiles, stats, monthly game archives).
- **[`Stupidoodle/chess-com-api`](https://github.com/Stupidoodle/chess-com-api)** — Lightweight Python client for querying player game histories and PGN archives.

### Engine Evaluation & Game Analysis Pipelines

- **[`goodvibs/eval.bar`](https://github.com/goodvibs/eval.bar)** — Reference implementation combining Stockfish evaluation with Chess.com/PGN game review workflows.
- **[`NiravRVaghasiya/chess-analysis-engine`](https://github.com/NiravRVaghasiya/chess-analysis-engine)** — Pipeline architecture turning raw PGNs into per-move engine evaluations, move classifications, and coaching insights.

### Interactive Board & Frontend Libraries

- **[`jhlywa/chess.js`](https://github.com/jhlywa/chess.js)** — TypeScript/JavaScript chess move validation, PGN/FEN parsing, and game state management.
- **[`Clariity/react-chessboard`](https://github.com/Clariity/react-chessboard)** — React chessboard component for interactive move input, arrow annotations, and scenario drills.
- **[`lichess-org/chessground`](https://github.com/lichess-org/chessground)** — High-performance open-source chess UI board library used by Lichess.

---

## System Architecture

Keep **move evaluation and tactical tagging deterministic** (`python-chess` + Stockfish) and constrain the **LLM coaching layer** to explain engine-verified lines and statistics.

```text
Chess.com PubAPI (Monthly Archives / PGNs)
                 │
                 ▼
  Ingestion & FEN/Eval Cache (PostgreSQL + Redis/SQLite)
                 │
                 ▼
  Deterministic Analyzer (python-chess + Stockfish)
    ├── Move deltas, ACPL, accuracy %, game-phase splits
    ├── Mistake/blunder tagger (hanging pieces, missed tactics, time trouble)
    └── Weakness aggregator (openings, endgames, recurring motifs)
                 │
                 ├──► Coach Explainer (LLM grounded in eval + motif tags)
                 └──► Scenario Generator (Custom FENs + target move/goal)
```

---

## Quickstart

Requires Docker, Python 3.12 and Node 20. Stockfish is only needed for real
analysis (the demo seed and frontend mocks do not need it).

```bash
cp .env.example .env
make install          # create backend/.venv and install deps
make up               # start PostgreSQL on localhost:5433
make migrate          # alembic upgrade head
make seed-demo        # demo user: demo, 10 games, tags, skills, 8 drills
make api              # http://localhost:8000/docs
make worker           # background sync pipeline worker (second terminal)
make frontend-install && make frontend-dev   # http://localhost:5173
```

The API only enqueues the sync job; `make worker` is what actually fetches,
analyses and scores games. If the home page stays on "Queued", the worker is
not running. Health is available at `/api/health` (and `/health` for probes).

Run all `make` targets from the repository root. There is no Makefile inside
`backend/` or `frontend/`, so `make frontend-install` there reports "No rule to
make target".

Run the checks:

```bash
make test             # unit + integration (no Stockfish)
make test-engine      # requires Stockfish
make lint
```

Docker-only alternative: `docker compose up` (db + api + worker + frontend).

## Repository layout

```
backend/app/core/       shared config, contracts, chess/winprob helpers
backend/app/db/         SQLAlchemy models, session, repositories
backend/app/ingestion/  Chess.com PubAPI + PGN replay
backend/app/analysis/   Stockfish pool, eval cache, per-move analysis
backend/app/tagging/    deterministic motif detectors + weakness profiles
backend/app/scoring/    skill dimensions, baselines, confidence
backend/app/scenarios/  engine-validated drills + spaced repetition
backend/app/coach/      facts, prompts, strict validator, template fallback
backend/app/jobs/       DB-backed queue, worker, pipeline
backend/app/api/        FastAPI routers
frontend/               React 18 + Vite + TypeScript UI
docs/plans (docs/)      build plans 00–09
progress/               per-plan build notes
```

See [`docs/architecture.md`](docs/architecture.md), [`docs/AGENT_ONBOARDING.md`](docs/AGENT_ONBOARDING.md),
[`docs/REFERENCES.md`](docs/REFERENCES.md) and [`CONTRIBUTING.md`](CONTRIBUTING.md). The deterministic-core rule:
**the LLM explains verified facts, it never produces moves or evaluations.**

