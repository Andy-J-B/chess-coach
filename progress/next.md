1. Live LLM validation — I tested the coach with fake clients and the no-key fallback. Set ANTHROPIC_API_KEY in .env and run a few real move/profile explanations to judge output quality.
2. Real Chess.com sync — Use your own account and confirm recent games ingest/analyse end-to-end. This is the best way to tune static scoring baselines against real data.
3. Stockfish path — If your install is not at /opt/homebrew/bin/stockfish, adjust STOCKFISH_PATH.
4. Reference repos — They remain pinned by SHA in docs/REFERENCES.md; no code was vendored. If you want them cloned locally for browsing, say so and I can add a pinned references/ checkout workflow.
5. Product review — The dashboard/drill copy and visual design are functional MVP defaults; a pass by you on wording and UX priorities would be more valuable than more automated changes.

Improve drills
practice this doesn't seem tailored? If it says opening was bad or theory was lost, then drill should be tailored to theory, opening
