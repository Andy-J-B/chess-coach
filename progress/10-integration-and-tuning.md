# Phase D — Integration, e2e and tuning — DONE

**Status:** complete. All plans 09, 01, 02, 08, 03, 07, 04, 05 and 06 are merged.
Phase D adds a real end-to-end pipeline test, aligns local commands with CI,
extends type-checking to every new package and splits the frontend bundle per
route.

## What was done

### End-to-end pipeline test
- `backend/tests/integration/test_e2e_pipeline.py` (marked `engine`) starts from a
  real Chess.com-shaped PGN, parses and inserts it, runs Stockfish analysis,
  tagging, weakness aggregation, skill scoring, scenario generation and the
  coach profile fallback.
- Asserts the persisted game is analysed/tagged, moves have evals, a blunder is
  classified, skill rows exist for `all`, at least one engine-validated scenario
  is created, and the grounded coach returns a validated template explanation.

### Tuning / quality
- `make test` now runs `pytest -m "not engine"` to match the README promise;
  `make test-engine` runs only Stockfish tests.
- CI mypy scope now covers `app/scoring`, `app/scenarios` and `app/coach`, matching
  the Makefile.
- Frontend routes are lazy-loaded with `React.lazy` + `Suspense`; the production
  bundle is split (largest chunk ~354 kB for Recharts instead of one ~790 kB
  chunk). Playwright smoke still passes.

### Final verification
- Backend non-engine: `251 passed, 5 deselected`.
- Backend engine: `5 passed, 251 deselected`.
- `make lint`: ruff, format and mypy clean across all backend packages.
- Frontend: generated schema, format, lint, typecheck, Vitest (4 tests), build and
  Playwright smoke all pass.

## Things to note / limitations
- The reference repositories remain pinned by commit SHA in `docs/REFERENCES.md`;
  no third-party code is vendored, and no AGPL code was copied.
- The e2e test intentionally uses a tiny game to stay fast; it is not a
  statistical validation of scoring or drill quality.
- The demo seed still uses curated skills/weaknesses/scenarios; a real sync
  replaces computed rows but leaves curated scenarios.
- The LLM path is tested with fakes; no live OpenRouter call is part of CI.
- The in-process rate limiters (sync and coach) are per-process, not shared
  across workers.

## Further features / ideas
- Add a nightly job that runs a real user sync against Chess.com in a staging
  environment and reports drift in scores/scenario counts.
- Add browser-level API integration tests (Playwright against the real FastAPI
  server, not MSW) for sync → dashboard → drills.
- Add the optional `scripts/eval_coach.py` harness and record validator pass-rate
  per prompt version.
- Replace static scoring baselines and in-process limiters once there is real
  multi-user traffic.
- Add performance budgets/telemetry for engine analysis and scenario validation.
