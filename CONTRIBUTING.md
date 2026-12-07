# Contributing

## Module ownership

| Area | Path | Contract owner |
|---|---|---|
| Shared types/config/errors | `backend/app/core/` | docs/00 |
| DB models + migrations | `backend/app/db/`, `backend/alembic/` | docs/09 |
| Ingestion | `backend/app/ingestion/` | docs/01 |
| Engine analysis | `backend/app/analysis/` | docs/02 |
| Tagging + weaknesses | `backend/app/tagging/` | docs/03 |
| Skill scoring | `backend/app/scoring/` | docs/04 |
| Drills + SRS | `backend/app/scenarios/` | docs/05 |
| Coach | `backend/app/coach/` | docs/06 |
| API + jobs | `backend/app/api/`, `backend/app/jobs/` | docs/07 |
| Frontend | `frontend/` | docs/08 |

## Hard rules

1. **Deterministic core / LLM explains only.** No LLM call may decide a move,
   evaluation, tag, scenario solution or score.
2. Stored engine evaluations are **White POV**; win% is **mover POV**.
3. Every pipeline stage is idempotent and safe to re-run.
4. Do not copy AGPL/GPL source. Reimplement ideas.
5. New shared behaviour goes in `app/core/` with tests before it is consumed.

## Checks

```bash
make install
make up
make migrate
make test        # unit + integration (no Stockfish required)
make test-engine # requires Stockfish
make lint
```
