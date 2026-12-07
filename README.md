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
