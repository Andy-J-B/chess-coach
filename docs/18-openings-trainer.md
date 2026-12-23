# Opening trainer (curated book)

A practice-only opening trainer driven by a curated book. No database tables,
Stockfish, or LLM calls are involved.

## Backend

- Book data lives in `backend/app/openings/book.json`: 12 popular openings with
  3–5 lines each. Every opening has coach branching for both player colors.
- `backend/app/openings/book.py` builds a deterministic graph per opening and
  provides start, move, and hint logic.
- Endpoints:
  - `GET /api/openings` — catalog with ECO, name, summary, line count, and
    variation names.
  - `POST /api/openings/{opening_id}/start` — body
    `{player_color, avoid_uci?}`. Starts from the root and auto-plays the
    coach's leading moves until it is the player's turn.
  - `POST /api/openings/{opening_id}/moves` — body
    `{player_color, history_uci, move_uci, avoid_uci?}`. Legal non-book moves
    return HTTP 200 with `accepted: false` and the unchanged state, so the
    client can reject without mutating the board. Non-book moves never advance
    history. Book moves advance the line and the coach replies with a book
    move when one is available.
  - `POST /api/openings/{opening_id}/hint` — body
    `{player_color, history_uci}`. Returns the book continuations from the
    current position for revealing moves.
- Missing openings return 404. Malformed/invalid history, wrong turn, illegal
  moves, and moves after completion return 422.
- `avoid_uci` asks the coach (or starting move selection) to pick a different
  continuation when one is available, which drives restart variations.

## Frontend

- New top-level **Openings** tab at `/u/:username/openings`.
- `OpeningsPage` shows the curated catalog, lets the player select an opening
  and side, and hosts `OpeningTrainer`.
- `OpeningTrainer` reuses the shared board, move history, and chess move
  utilities:
  - Board drag/drop, keyboard UCI/SAN entry, and revealed book moves all submit
    through the move endpoint.
  - Wrong or illegal moves show feedback while leaving the board and history
    unchanged; the player can retry or press **Reveal book moves**.
  - History moves are clickable to review past positions; input is disabled
    while reviewing.
  - **Restart** starts a fresh session and passes the coach's previous reply as
    `avoid_uci` so the coach varies the line when another branch exists.
  - Once a line is complete, **Continue vs Stockfish** hands the final position
    and full opening move history to the shared `PlayVsStockfish` component, so
    the player can keep playing with Stockfish top plays and move ratings from
    where the book ended. If it is Stockfish's turn, it moves automatically;
    **Back to opening** returns to the completed book line.
- Mock mode mirrors the backend book in `frontend/src/mocks/openings.json` and
  implements the same deterministic graph/start/move/hint behavior in
  `frontend/src/mocks/openings.ts`, wired into MSW handlers.

## Checks

- Backend: `pytest backend/tests/unit/test_openings.py
  backend/tests/integration/test_openings_api.py` (plus lint/mypy).
- Frontend: `make frontend-check`, `make frontend-build`,
  `make frontend-e2e`.
