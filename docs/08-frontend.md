# 08 — Frontend (React + TypeScript)

**Depends on:** 00 (types), 07 (OpenAPI). **Can start immediately** using mocks (MSW) generated from the contract in 00 §8 and 07.
**Owns:** `frontend/`

## Goal
A clean, fast UI to: sync games, review games move-by-move with engine eval and coach explanations, view skill and weakness dashboards, revisit costly mistakes at their exact positions, and play interactive drills.

## Stack
Vite + React 18 + TypeScript (strict), React Router, TanStack Query, `react-chessboard` (board UI), `chess.js` (client-side move validation/legal moves only — **never** for evaluation), Recharts (eval graph, radar), Tailwind CSS, `openapi-typescript` + `openapi-fetch` for typed client, MSW for mocks, Vitest + Testing Library + Playwright (smoke e2e).
Note: `chessground` is a valid alternative board library; stay with `react-chessboard` unless arrow/annotation needs can't be met.

## Setup tasks
1. Scaffold project, ESLint/Prettier, path aliases, env `VITE_API_URL`.
2. `npm run gen:api` → generates `src/api/schema.d.ts` from `${API}/openapi.json` (fall back to a checked-in `openapi.snapshot.json` produced from plan 07).
3. MSW handlers in `src/mocks/` serving a demo dataset (one demo user, 10 games, 1 fully annotated game, 8 scenarios). Toggle with `VITE_USE_MOCKS=true`.

## Pages & components

### `/` Home / Sync
- Username input → `POST /sync` → progress bar polling `GET /jobs/{id}` every 1.5 s showing stage names (ingest, analyze, tagging, scoring, scenarios).
- Persist last username in `localStorage`. Error states: user not found, rate limited, job failed (show warnings).

### `/u/:username` Dashboard
- **Skill radar** (Recharts) for `tactics, opening, endgame, time_management` with baseline overlay; below, cards per dimension: score, delta vs baseline, trend arrow, confidence badge, "estimated baseline" tooltip, expandable `components`.
- Scope tabs: All / Bullet / Blitz / Rapid.
- **Weakness list**: ranked `WeaknessItem`s with rate, severity bar, "Practice this" → `/u/:username/drills?focus=<key>` and "Review N mistakes" → `/u/:username/review?focus=<key>`.
- **Coach summary** panel (`GET /summary`) with loading skeleton and "fallback" label if `used_fallback`.
- Recent games table (result, accuracy, blunders, opening) → game review.

### `/u/:username/review` Mistake Review
- Fetch `GET /users/{username}/mistakes` with scope, weakness focus and sort (`worst` = win% lost, `recent` = game end time).
- Card per stored mistake: classification, played SAN, engine-preferred SAN, win% lost, phase/tags, opening, opponent, result and date.
- "Open this position" → `/games/:id?ply=N`; "Practise this drill" → `/u/:username/drills?scenario=<id>` when a scenario is linked, otherwise the weakness-focused drill queue.
- Show server-provided facts only: no new evaluation and no claim that alternative moves are accepted.

### `/games/:id` Game Review
- Left: `Board` component (orientation = user color, with a "Flip board" control), move navigation (keyboard ←/→/Home/End), highlight last move, optional engine best-move arrow (green) and played-move arrow (red) for selected mistake, and player annotations (right-drag to draw arrows, right-click a square to highlight; annotations clear when the position changes).
- Right: move list in SAN pairs with classification icons/colors (blunder ??, mistake ?, inaccuracy ?!), tags as chips, clock/time spent column.
- Below: **eval graph** (win% over plies, user POV) with markers on blunders; clicking jumps to ply. Phase bands shaded.
- **Coach panel**: when a mistake move is selected, fetch `GET /moves/{id}/explanation`; show headline, what happened, better line (clicking SAN plays the line on a *preview board* without altering main state), lesson, and "Drill this position" if a scenario exists (match by source move).
- Deep link `?ply=N` selects that ply. For a user mistake with a stored `best_uci`, "Try this position again" opens `fen_before` on an interactive board; the client only checks the attempt against the stored `best_uci` (no engine call) and shows the stored `best_san` for comparison.
- Filter toggle: "Only my mistakes".

### `/u/:username/drills` Drill Player
- Fetch `GET /scenarios/queue`; show one at a time: theme label (no spoilers beyond hint tag), difficulty, progress `3/10`. `?scenario=<id>` opens that exact scenario.
- After solving, link back to the source game position (`?ply=N`) and, when the scenario is tagged, to the matching weakness review.
- Interactive board oriented to the player's colour from the source game (`user_color` on the scenario, falling back to `side_to_move`): user drags a legal move (validated by `chess.js`) → `POST /attempts {moves_uci}`. The move input is focused on load and accepts UCI (`e2e4`) or SAN (`Nf3`, `O-O`) followed by Enter. Response drives UI: wrong → shake + feedback + retry (max 3 then offer reveal); correct → show feedback; if `next_opponent_move` returned, pause ~1s with a slow slide animation and block input until the reply lands, then await the user's next move; when `done` → show full solution line and "Next". The board highlights the last played move's squares. Use the Back/Forward buttons or keyboard ←/→ (Home/End) to step through the played moves; stepping into the past disables input until you return to the live position.
- Hint button → `GET /hint?level=1` then `2`; track hints used.
- Keyboard accessible; touch support (tap-to-move option for mobile).
- Session summary screen: solved %, time per puzzle, themes missed.

### Shared components
`Board` (wraps react-chessboard; props: fen, orientation, arrows, onMove, interactive, onFlip), `EvalBar`, `EvalGraph`, `MoveList`, `ClassificationBadge`, `TagChip`, `SkillRadar`, `WeaknessCard`, `ProgressStepper`, `ErrorBanner`, `ConfidenceBadge`.
Both board pages expose a "Flip board" control (`onFlip`) that toggles the viewing side; the flip resets when a new game or drill loads. Right-click drag draws arrows and right-click toggles a square highlight; both annotations reset when the FEN changes.

## UX / quality requirements
- Responsive (≥ 360 px wide); board scales to container; no horizontal scroll.
- Accessible: aria labels on controls, color-blind safe classification icons (not color only), focus management in drill flow.
- Loading + empty + error states for every query.
- No chess evaluation logic in the client: show server-provided numbers only.
- Theming: light/dark via CSS variables.

## Acceptance criteria
- With `VITE_USE_MOCKS=true`, all routes work end-to-end with no backend.
- Typed client compiles; `tsc --noEmit` and ESLint clean.
- Drill flow component test: wrong move → feedback; correct move → completion; multi-step scenario handled.
- Game review: keyboard navigation test; selecting a mistake shows arrows and loads explanation; `?ply=N` opens the exact position and retrying compares against the stored best move.
- Mistake review: list, weakness filter and sort are driven by the API and link back to the game ply and drill.
- Lighthouse a11y ≥ 90 on dashboard.
- Playwright smoke test against mocks: sync → dashboard → open game → solve a drill.

## Tests
Vitest for hooks/components; Playwright smoke; MSW shared between dev & tests.
