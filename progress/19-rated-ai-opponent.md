# 19 — Approximate-strength AI opponent

## Implemented

- Added `/u/:username/play` with New game setup: colour, latest rated game,
  latest rating for a time class, adjustment offset, or a custom 400–3000 target.
  Settings are stored per username in browser storage; games are not saved.
- Added `GET /api/users/{username}/play-ratings`, derived from rated ingested
  games and grouped for Rapid, Blitz, Bullet and Daily.
- Added `POST /api/engine/opponent-move`, backed by the deterministic
  `elo-softmax-v1` policy and its own engine pool. Same game seed + position +
  target returns the same legal move; no server state or LLM is involved.
- Continuation boards (drills, openings, revisit) now use the saved opponent
  setting. Analysis remains full-strength Stockfish, with top moves and move
  grades still visible during play.
- No database migration or new tables.

## Limitations

- Strength is approximate. The policy has distribution tests showing higher
  targets make smaller errors, but it has not been calibrated against rated
  human games. UI copy always says “Approx.”
- Bot games are untimed and cannot reproduce time-pressure mistakes.
- Preferences do not follow the user to another browser/device yet.
