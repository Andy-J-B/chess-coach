1. Live LLM validation — I tested the coach with fake clients and the no-key fallback. Set OPENROUTER_API_KEY and COACH_MODEL (an OpenRouter slug such as `anthropic/claude-haiku-5.5`) in .env and run a few real move/profile explanations to judge output quality.
2. Real Chess.com sync — Use your own account and confirm recent games ingest/analyse end-to-end. This is the best way to tune static scoring baselines against real data. Use `make timings ARGS="--job <id>"` to see the stage/engine breakdown; the first backfill showed analysis is engine-bound.
3. Stockfish path — If your install is not at /opt/homebrew/bin/stockfish, adjust STOCKFISH_PATH.
4. Reference repos — They remain pinned by SHA in docs/REFERENCES.md; no code was vendored. If you want them cloned locally for browsing, say so and I can add a pinned references/ checkout workflow.
5. Product review — The dashboard/drill copy and visual design are functional MVP defaults; a pass by you on wording and UX priorities would be more valuable than more automated changes.

## Drill tailoring (done)
- Practice links now filter by the real weakness key; opening, endgame, time and
  conversion weaknesses get matching scenarios, and opening drills include
  ECO/name context.
- Remaining product decision: opening theory losses below the engine's 10 win%
  lesson threshold are still rejected. If those should become drills too, add an
  explicit opening-specific threshold rather than lowering the global one.
