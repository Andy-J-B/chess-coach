# Keep-playing layout, history review and past-position top plays — done

- Keep playing now uses the same two-column layout as drills: board + move
  navigation on the left, Stockfish controls and move history on the right.
- The full move history (source-game opening, drill line and continued play) is
  passed into the play board. Moves are clickable, and Back / Forward / Live
  controls step through past positions.
- Stockfish's top plays update for whichever position is displayed, including
  past positions and positions where either side is to move. Scores are shown
  from the side-to-move's point of view, and the top move gets a board arrow.
- Playing or entering moves is disabled while reviewing a past position; use
  Live position (or jump to the latest move) to continue the game.
- Evaluations are computed on the fly through the existing `/api/engine/evaluate`
  endpoint (no database writes); results are only cached in browser memory for
  the current visit so revisiting a move is instant.

## Follow-up: layout + StrictMode stall fix

- Move history now sits above the top-plays/input card in the right column.
- The "Play against Stockfish" box was removed; its status chips and
  Restart / Back to drill controls moved into a compact card below the board.
- Fixed the dev-only "Stockfish is thinking…" stall: StrictMode replays mount
  effects, and the unmount cleanup was invalidating the in-flight engine
  request without allowing the replayed effect to start a new one. Added a
  StrictMode regression test.

## Follow-up: branch from past positions + reveal best-move arrow

- Stepping back to a position where it is the player's turn now lets them play a
  new move. The future line from the old game is discarded and Stockfish
  continues from the new branch.
- The best-move arrow is no longer shown automatically. A "Show best move"
  button in the top-plays card reveals it for the current position (and hides
  again when navigating to another position); clicking again hides it.

## Follow-up: top plays above move history

- In Keep playing, the Stockfish top-plays / move-input card is now above the
  Move history card in the right column.
