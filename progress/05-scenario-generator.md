# Plan 05 — Scenario (drill) generator — DONE

**Status:** complete. `app/scenarios/` generates engine-verified drills from real
mistakes, validates them for unambiguity, grades attempts (including multi-step
PVs), and schedules them with Leitner spaced repetition. The API and job
pipeline now use the real module instead of returning empty lists.

## What was built

### Generation (`generator.py`)
- `generate(session, user_id, count=20, focus_tags=None, *, focus_key=None)`
  selects up to 200 candidate user moves plus focused candidates for the top-5
  weaknesses, then interleaves them across weakness ranks. An opening or endgame
  weakness is no longer pushed behind a long tail of tactical blunders.
- `focus_key` restricts a run to one weakness key such as `opening:B12:black`;
  `app/scenarios/focus.py` maps tactic, opening, endgame, time and conversion
  keys to the right scenario type and theme tags.
- Opening repairs carry `opening_deviation` plus ECO and use the stored opening
  name in the level-1 hint. Endgame drills lead with
  `failed_conversion`/`failed_to_hold` and the endgame type.
- Draft mapping covers all five scenario types:
  - `blunder_fix` for blunders and big mistakes (`win_loss ≥ 15`).
  - `missed_tactic` for missed opportunities, with `force_mate` when
    `missed_mate` is tagged and `win_material` otherwise.
  - `recurring_motif` when the missed move shares a top weakness motif.
  - `endgame_drill` for `failed_conversion` / `failed_to_hold`.
  - `opening_repair` for `opening_deviation`.
- Persists only validated drafts; de-duplicates by `(fen_key, scenario_type)`
  within a run and against existing rows; caps 3 scenarios per source game.
- Accepts an injected `engine` or `cache`, so tests validate without Stockfish.

### Validation (`validator.py`)
- MultiPV=3 at the analysis depth plus the configured validation depth bonus.
- Accepted moves are within 3 win% (mover POV) of the best; rejects positions
  with more than 3 accepted moves for tactic goals.
- Rejects when the best move is < 10 win% better than the played move, when a
  mate-in-≤5 is required but absent, and when non-conversion positions are
  already beyond ±800cp.
- PV is trimmed to 8 plies and replayed to guarantee legality.
- Difficulty heuristic (1–5) documented in code and README; hints are
  deterministic motif + piece/square strings.

### Attempts (`validator.py`)
- Grades user-only move lists against the stored PV; returns the opponent reply
  as `next_opponent_move` and only reveals `solution_pv` when done or when
  `reveal=true`.
- Supports multi-step PVs, accepts alternative first moves, and reports the
  previous/next Leitner box and due date.

### Spaced repetition (`srs.py`)
- Boxes 1–5, intervals `[0, 1, 3, 7, 21]` days, correct promotes, wrong resets.
- `queue` orders never-attempted drills by weakness severity, then due drills
  oldest-first. Severity now uses the same weakness→scenario mapping, so opening
  and endgame drills no longer score as zero and sink to the end of the queue.
- The job pipeline’s `generate_scenarios` stage calls the real generator.

### Frontend focus
- `DrillsPage` parses `?focus=<weakness key>` with the same category rules and
  filters by scenario type plus ECO/endgame/theme tag. Opening drills show a
  "Find the theory move" prompt.
- A focus with no matching drills shows an honest empty state and a "Show all
  drills" link instead of silently falling back to unrelated scenarios.

## Tests / fixtures
- `tests/unit/test_scenario_focus.py` — weakness-key parsing and scenario
  matching for tactic/opening/endgame/time/conversion.
- `tests/unit/test_scenario_validator.py` — accepted-move tolerance, rejection
  rules (too many alternatives, trivial gap, trivial eval, long mate), PV
  trimming/legality, difficulty bounds, SRS transitions, hints.
- `tests/integration/test_scenario_generator.py` — fake-cache generation,
  de-duplication across runs, engine rejection, focus-tag filtering, queue
  ordering, multi-step/alternative/wrong/reveal attempts, and a real-Stockfish
  generation test marked `engine` that replays every accepted/PV move.
- Full suite: `198 passed, 4 deselected` (non-engine), plus the engine test.
- `ruff`, `ruff format --check`, and mypy (now including `app/scenarios`) are
  clean.

## Things to note / limitations
- Alternative accepted first moves currently end the drill because continuing
  would require an engine-chosen reply at attempt time. The stored PV only
  covers the rank-1 branch.
- The documented “≥40% from top-3 weaknesses” mix is approximated by candidate
  ranking, not enforced as a hard quota.
- `recurring_motif` does not yet require the motif to appear in multiple games.
- Scenario generation runs the engine during sync; on large histories this is
  the slowest stage. The EvalCache prevents repeated work across runs.
- The demo seed still contains curated scenarios; a sync will add/keep
  engine-validated ones without deleting the curated rows.

## Further features / ideas
- Continue alternative accepted moves with a cached engine reply so every line
  is playable to a goal.
- Enforce the weakness-mix quota and diversity across scenario types.
- Add a “replay the full game from this mistake” mode against a limited-strength
  engine.
- Filter the Lichess CC0 puzzle DB by mapped themes and user rating as a stretch
  source.
- Track scenario mastery over time and surface it next to skill trends.
- Add per-theme accuracy stats from attempts to feed back into weakness
  severity.
