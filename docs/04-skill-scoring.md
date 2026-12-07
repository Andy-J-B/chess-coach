# 04 — Skill Scoring & Benchmarking

**Depends on:** 00, 02 (`moves`, `game_stats`), 03 (`move_tags`, `weakness_profiles`)
**Owns:** `backend/app/scoring/`

## Goal
Produce 0–100 scores on specific skill dimensions (beyond raw rating), compare them to a rating-band baseline, show trend, and always express confidence.

## Be honest about baselines
We have no ground-truth population data in the MVP. Implement baselines in a **swappable** way:
1. `baselines.json` — per rating band (e.g. 600–800, …, 2000+) × time class × dimension: expected metric values. Seed with **clearly labelled approximate values** (derive from public Lichess/Chess.com accuracy statistics if you can find them; otherwise document assumptions). Include `"source"` and `"estimated": true` fields. The API/UI must surface `estimated`.
2. **Opponent-relative baseline (data-driven):** for every analyzed game we also have the opponent's moves. Compute the same metrics for opponents rated within ±100 of the user and use them as an empirical baseline once ≥ 100 opponent-moves per dimension are available. Prefer this over the static JSON when sample is sufficient.
3. **Self-relative trend:** compare latest window vs previous window of the same size.

## Dimensions & raw metrics
Each dimension → raw metrics → a score via a monotonic mapping function (documented, unit-tested). Use piecewise-linear mapping from raw metric to 0–100 with anchor points in config.

| Dimension key | Raw metrics (user moves, window) | Notes |
|---|---|---|
| `tactics` | blunder rate/100 moves; fraction of missed-opportunity situations converted (`best` or within 5% win loss when engine best was tactical = had `missed_tactic` candidates); `hung_piece` rate | A "tactical opportunity" = a user move where `second_best` gap ≥ 15 win% (only one good move) — success = played it |
| `opening` | mean eval at ply 20 (user POV, clipped); fraction of games with `opening_deviation`; opening-phase accuracy | Weight opening-phase accuracy highest |
| `endgame` | endgame-phase accuracy; conversion rate = games won / games reaching endgame with eval ≥ +200; hold rate = games not lost / games reaching endgame with eval ∈ [-300,-100] | Requires ≥ 5 endgame games else confidence=low |
| `time_management` | blunder rate in time trouble vs outside; fraction of games entering time trouble; flag losses (`termination=timeout` losses while eval ≥ 0); avg time spent on high-complexity positions vs trivial | Skip for daily |
| `overall_accuracy` | mean per-game accuracy over window | Reference only |

Output type `SkillDimensionScore` from 00 §6 including `components` (raw metrics with names) so UI can show the "why".

## Confidence
`sample_size` = relevant unit count (moves or games depending on dimension). `confidence`: `low` (< 20 games or < 300 moves), `medium` (< 50 games), `high` otherwise. Dimension-specific minimums override. If sample is below a hard floor return `score=None`-like behavior: set `confidence="low"` and still return value but UI greys it out (document).

## Windows & scopes
- Windows: last N games (default 50) and previous N for trend.
- Scopes: `"all"`, `"bullet"`, `"blitz"`, `"rapid"`; do not mix time classes in baseline comparison except in `all`.
- Rating band chosen from the user's mean rating in the window for the scope.

## Tasks
1. `baselines.json` + loader `Baselines.get(rating, time_class, dimension)`.
2. `dimensions.py`: one pure function per dimension taking pre-fetched rows (dataclasses) → `(raw_metrics dict)`; `mapping.py` score mapping.
3. `service.py`: `compute_skills(session, user_id, scope, window) -> list[SkillDimensionScore]`, persist to `skill_scores`; `run(session, user_id, game_ids)` stage entrypoint recomputing all scopes with enough games.
4. Opponent-metrics path: reuse same metric functions with `is_user_move=false` rows filtered to rating-band-matched opponents.
5. Document formulas in `backend/app/scoring/README.md` (short).

## Acceptance criteria
- Pure functions are deterministic and unit-tested with hand-computed examples.
- Monotonicity: fewer blunders per 100 moves never decreases `tactics` score (property test).
- With < 20 games, every dimension has `confidence="low"`.
- Trend is `None` when no previous window exists.
- Scores always in [0, 100]; no NaN/inf when denominators are zero (return metric 0 / skip with low confidence).

## Tests
- Unit tests per dimension with synthetic rows.
- Property tests (`hypothesis`) for mapping monotonicity and bounds.
- Integration: seed DB with 60 synthetic games → verify output shape matches `SkillDimensionScore`.
