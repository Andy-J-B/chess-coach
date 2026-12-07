# Architecture

```text
Chess.com PubAPI (monthly archives, PGN + clocks)
        │  httpx client, ETag cache, 1 req/host
        ▼
Ingestion (python-chess replay) ──► users / games / moves
        │
        ▼
Deterministic analysis (Stockfish UCI, MultiPV=2)
  ├── position_evals cache keyed by (fen_key, engine_version, depth, multipv)
  ├── win% / accuracy / classification / phase per move
  └── game_stats (ACPL, accuracy, blunder counts)
        │
        ▼
Tagging (pure python-chess detectors + SEE)
  ├── move_tags (motifs, missed/allowed tactics, time trouble, conversion)
  └── weakness_profiles (ranked, minimum evidence)
        │
        ├──► Skill scoring (5 dimensions, baselines, confidence)
        ├──► Scenario generator (engine-validated drills + Leitner SRS)
        └──► Coach explainer (facts → LLM prose → strict validator → template fallback)
        │
        ▼
FastAPI REST API ◄── DB-backed job queue (FOR UPDATE SKIP LOCKED) ◄── worker
        │
        ▼
React 18 + Vite + TypeScript (TanStack Query, react-chessboard, Recharts)
```

**Invariant:** engine evaluation, move classification, tags, scenario solutions
and scoring are deterministic code. The LLM only rewrites verified facts into
prose; any unverifiable output is rejected and replaced by templates.

## Pipeline stages

`sync_user` job: `ingest → analyze → tag → aggregate → score → generate
scenarios`. Every stage upserts and is safe to re-run.
