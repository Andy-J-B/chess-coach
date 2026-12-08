# Plan 08 — Frontend — DONE

**Status:** complete. All four routes work against MSW fixtures with
`VITE_USE_MOCKS=true`, and against the real API with it unset. Typed client,
component tests, and the Playwright smoke flow are green.

## What was built

### Tooling & client
- Vite 5 + React 18.3 + TypeScript strict, React Router 6, TanStack Query 5,
  Tailwind 3, Recharts 2, `react-chessboard` 4.7, `chess.js` 1.4.
- `src/api/client.ts` — `openapi-fetch` client over the generated
  `src/api/schema.d.ts`, `ApiError` with problem-JSON `detail`/`code`, and
  typed helpers for every endpoint the UI uses.
- `src/api/queries.ts` — TanStack Query hooks, including 1.5 s job polling that
  stops on `done`/`failed`.
- `npm run gen:api` regenerates types from
  `backend/tests/fixtures/openapi.json`; the generated file stays gitignored.

### Pages
- `/` — username form, demo shortcut, localStorage persistence, live
  `ProgressStepper` over ingest → analysis → tagging → scoring → scenarios,
  user-not-found / rate-limited / failed-job states with warning details.
- `/u/:username` — skill radar with baseline overlay, per-dimension cards
  (score, delta, trend, confidence, estimated-baseline tooltip, expandable
  components), All/Bullet/Blitz/Rapid tabs, ranked weakness list with severity
  bars and "Practice this" links, coach summary with fallback label, recent
  games table.
- `/games/:id` — board oriented to the user's colour, last-move highlight,
  keyboard navigation (←/→/Home/End), move list with classification icons and
  clock, mistake arrows (green best / red played), eval graph with blunder
  markers and phase shading, tag/clock chips, coach panel for the selected
  user mistake, "Only my mistakes" filter.
- `/u/:username/drills` — queue with focus filtering, drag or UCI-text input
  (keyboard/touch fallback), hint levels 1–2, wrong-answer feedback and shake,
  reveal after three misses, opponent replies animated from
  `next_opponent_move`, solution line in SAN, and a session summary (solved,
  attempt accuracy, hints, average time, themes missed).

### Shared components
`Board`, `EvalBar`, `EvalGraph`, `MoveList`, `ClassificationBadge`, `TagChip`,
`SkillRadar`, `WeaknessCard`, `ProgressStepper`, `ErrorBanner`,
`ConfidenceBadge`, `Loading`, plus a light/dark theme toggle driven by CSS
variables.

### Mocks & tests
- `src/mocks/data.ts` — demo user, 10 games, one fully annotated 20-ply game,
  5 skill dimensions, 6 weaknesses, 8 scenarios, coach summaries and a
  stepwise fake job. Game moves are replayed from PGN so every FEN is real.
- `src/mocks/handlers.ts` — MSW 2 handlers for all routes, including attempt
  grading against each scenario's solution, hint levels, reveal, 404/422
  problem responses and scenario privacy (no solution in public payloads).
- MSW browser worker for dev (`VITE_USE_MOCKS=true`) and node server for
  Vitest; shared handlers.
- Vitest + Testing Library: dashboard (skills/weaknesses/scope/fallback),
  game review (keyboard + blunder explanation), drill player (wrong move,
  multi-step solve, reveal).
- Playwright smoke: sync → dashboard → game review → drill solve, with Vite
  started under mocks.

## Notable fixes
- `openapi-fetch` captures `globalThis.fetch` when the client is created, which
  bypassed MSW's patched fetch in tests. The client now resolves `fetch`
  lazily per request.
- `chess.js`'s `history()` returns nothing until a PGN is loaded; mock moves
  were empty until `loadPgn` was added.
- Vitest was collecting `e2e/*.spec.ts`; test discovery is now limited to
  `src/**/*.{test,spec}.{ts,tsx}`.

## Quality
- `tsc --noEmit`, ESLint (zero warnings), Prettier check and Vitest: clean.
- `npm run build` succeeds (single ~789 kB chunk; see limitations).
- Playwright smoke passes locally with Chromium.
- CI frontend job now runs `gen:api`, `format:check`, `lint`, `typecheck`,
  `test`, and `build`.
- Makefile gained `frontend-check`, `frontend-build`, and `frontend-e2e`.

## Things to note / limitations
- Lighthouse a11y ≥ 90 was not measured in this environment. Semantics, labels,
  focus handling and non-colour classification icons are in place, but the
  score should be confirmed with a Lighthouse run.
- The coach panel cannot play the engine's better line on a preview board yet:
  `MoveOut`/`CoachExplanation` expose only `best_san`, not a PV. Add
  `best_pv_uci` to the API (plan 04/06) and wire a preview board.
- Weakness "See examples" lists move ids as chips rather than deep-linking to
  the owning game, because `WeaknessItem` has no game id. A `move_id → game_id`
  lookup or route would close this.
- Scenario "Drill this position" links by tag; matching by `source_game_id` +
  `source_ply` needs a backend query.
- Bundle is a single chunk above Vite's 500 kB warning. Route-level
  `React.lazy`/`manualChunks` (Recharts and the chessboard are the heavy parts)
  would fix it.
- React 18 emits Recharts `defaultProps` warnings in tests; harmless until
  Recharts v3.
- The mock job advances one stage per poll, so the e2e sync takes ~10 s.

## Further features / ideas
- Add route-level code splitting and prefetch the dashboard after sync.
- Preview board for the best line once the API exposes PVs.
- Tap-to-move is provided by the board library; add an explicit mobile
  "tap source, tap target" hint and larger hit targets.
- Persist drill session progress (current scenario, stats) so a refresh does
  not restart the session.
- Add per-move "jump to drill" when a scenario exists for that source move.
- Add screenshot/visual regression tests for the dashboard and board.
- Add a theme-aware board palette and colour-blind-safe alternative arrows.
- Add keyboard-only drag alternative to the game review board (move list
  already covers navigation).
- Measure Lighthouse in CI and fail below the a11y budget.
