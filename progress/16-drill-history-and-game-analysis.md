# Drill history + per-game analysis view

## 1. Drill history from the source game — done

Drills now load the source game (`scenario.source_game_id`) and prepend every
move before `scenario.source_ply` to the board history. The move table shows the
opening/earlier moves grouped by move number, marks the drill position, and lets
you step back/forward through the whole sequence. Moves made inside the drill
continue to append to the same history. If the source game is missing or its
moves do not line up with the scenario FEN (e.g. curated scenarios) the drill
simply shows its own moves.

- `frontend/src/components/DrillMoveHistory.tsx` — move table with drill-position marker.
- `frontend/src/lib/chessMoves.ts` — `priorMoveHistory` validates alignment with the scenario FEN; `sanList` renders SAN.
- `frontend/src/pages/DrillsPage.tsx` — fetches source game, merges history, keeps pre-drill prefix on reveal.

## 2. Per-game Stockfish analysis view — done

The games API now exposes the full stored `GameStats` summary per game
(accuracy for both sides, ACPL for both sides, blunders/mistakes/inaccuracies,
and Stockfish depth). The new Games tab lists up to the last 50 games with those
stats, filters by time class, and links each game to the existing move-by-move
review page (eval graph, classifications, coach notes, retry). The review page
also shows a summary strip of the same Stockfish metrics.

### Cost

Stockfish runs locally as part of sync (`SYNC_MAX_ANALYSIS_GAMES=100` newest
first; the app syncs 50 games by default) — there is no paid engine/API cost.
It is CPU-bound (depth 16, MultiPV 2; roughly 0.2–0.4 s/position on a 4-engine
pool), and repeated FENs are cached. The optional LLM coach only rewrites
verified engine facts and requires `OPENROUTER_API_KEY`; it is never needed for
the analysis itself.

- `backend/app/api/schemas.py`, `backend/app/core/types.py`, `backend/app/api/serialize.py` — expanded `GameSummary` / `GameDetail`; `analysis_depth` moved to the base summary.
- `frontend/src/pages/GamesPage.tsx` — new `/u/:username/games` tab.
- `frontend/src/pages/GameReviewPage.tsx` — Stockfish summary strip.
- Mock data, OpenAPI snapshot, generated `schema.d.ts`, and tests updated.
