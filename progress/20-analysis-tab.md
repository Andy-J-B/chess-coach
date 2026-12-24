# Analysis tab

## Inline game analysis and feature actions — done

- The main **Games** tab is now **Analysis** (`/u/:username/analysis`; the old
  `/games` route remains as an alias). It lists the most recent 10 games in a
  selectable sidebar and loads the selected game's analysis inline instead of
  navigating to a separate page.
- Selecting a game updates `?game=<id>`; stepping through moves updates
  `?ply=<n>` so an exact analysis position is shareable. The standalone
  `/games/:id?ply=<n>` review page remains for deep links and dashboard/review/
  drill links.
- Each game row shows result, opening, accuracy, ACPL and blunder/mistake/
  inaccuracy counts. The inline analysis reuses a new shared
  `GameAnalysisView`: board navigation, eval bar/graph, move list, mistake
  retry, coach explanation, and new on-the-fly **Stockfish lines** for the
  viewed position (cached per FEN for the session via `/api/engine/evaluate`).
- Action buttons on the analysis:
  - **Study this opening** links to the curated opening trainer with the
    matching opening and the player's colour preselected
    (`/u/:username/openings?opening=<id>&color=<white|black>`). Matching uses
    the base opening name before the `:` variation, then the longest contained
    book name.
  - **Continue vs Stockfish** switches to the configured AI opponent from the
    viewed position with the game's earlier moves in the move history and a
    **Back to analysis** exit. Its inline opponent-strength control lets the
    player set an approximate rating (for example 1100) or use full-strength
    Stockfish for that continuation; full-strength analysis stays visible
    either way.
  - **Drill this motif**, **Try this position again** and the Chess.com link
    stay available in the coach panel/actions.

### Files

- `frontend/src/pages/AnalysisPage.tsx` — game list + inline analysis shell.
  Requested with `limit=10`; the dashboard's recent-games card keeps its own
  limit.
- `frontend/src/components/GameAnalysisView.tsx` — shared analysis view used by
  both the Analysis tab and `/games/:id`.
- `frontend/src/lib/openingMatch.ts`, `frontend/src/lib/engine.ts` — opening
  matching and shared engine-score formatting.
- `frontend/src/pages/OpeningsPage.tsx` — reads `opening` and `color` query
  params.
- `frontend/src/pages/GameReviewPage.tsx` — thin wrapper over
  `GameAnalysisView`.
- Tests: `frontend/src/__tests__/analysis.test.tsx`,
  `openingMatch.test.ts`, updated `openings.test.tsx` and e2e smoke.
