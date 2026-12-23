# Opening trainer — done

- Added a curated opening book (`backend/app/openings/book.json`) with 12
  popular openings and 3–5 lines each, plus deterministic graph logic in
  `backend/app/openings/book.py` (no Stockfish or LLM).
- Added API endpoints for list, start, move, and hint
  (`/api/openings`, `/api/openings/{id}/start|moves|hint`). Legal non-book moves
  return `accepted: false` without changing state; invalid input/illegal moves
  return 422 and missing openings 404.
- Added the top-level Openings tab at `/u/:username/openings` with catalog,
  side selection, board/UCI/SAN input, move history review, wrong-move
  rejection with retry, "Reveal book moves", completion messaging, and restart
  with coach variation via `avoid_uci`.
- Added deterministic mock-mode book/handlers, API client/query hooks,
  frontend tests, e2e smoke coverage, and an updated OpenAPI snapshot.
- Docs: `docs/18-openings-trainer.md`.

## Notes

- Practice-only v1: state is browser-local and no persistence table was added.
- Restart variation works for both a coach leading move (passed to start) and
  later coach replies (passed as `avoid_uci` when the player reaches the same
  history length on their next move).

## Follow-up: continue vs Stockfish after the opening

- A completed opening line now shows **Continue vs Stockfish**, handing the
  final position and full book history to `PlayVsStockfish`.
- Stockfish replies automatically when it is its turn after the book ended;
  the player gets top plays, move ratings, history review, and position restart.
- **Back to opening** returns to the completed trainer state.
- Added unit tests for both sides continuing and extended the e2e smoke flow.
