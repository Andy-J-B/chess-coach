# 19 — Approximate-strength AI opponent

## Goal

Let a synced player start a casual game against an opponent set near their own
rating, or a little higher, without weakening the full-strength analysis they
use to learn.

The displayed rating is an **approximate playing strength**. It is not a claim
to reproduce a person's style, time-pressure errors, or exact Chess.com Elo.

## Product decisions

- **No saved games.** The game lives in React state. Refreshing or leaving loses
  it. There is no game-session table or migration.
- **Analysis stays full strength.** Best moves and move grades remain visible
  during play. The target changes only how the opponent selects moves.
- **New Play page.** `/u/:username/play` has a New game setup (colour, target)
  and starts from the standard position.
- **Continuation boards use the saved setting.** Drills, openings and Revisit
  resolve the setting once when the board mounts and keep that target for the
  game. The Analysis page's **Continue vs Stockfish** panel also exposes an
  inline strength control: start from the saved approximate target, edit the
  rating (for example 1100), or switch that continuation to full-strength
  Stockfish.
- **No clock.** There are no draw offers, rating changes or clocks.
- **Preferences are browser-local.** They are stored per username and are not
  synced across devices until accounts/settings exist.

## Choosing a target

`GET /api/users/{username}/play-ratings` returns the latest rated game with a
user rating, plus the latest such game for Rapid, Blitz, Bullet and Daily.
Unrated games and games without a rating are ignored.

The preference source is one of:

1. `latest` (default) — latest rated game across all time classes.
2. A time class — latest rated game in that class.
3. `custom` — a target from 400 to 3000.

Derived sources allow an offset from -200 to +400 in steps of 50. Derived
targets are resolved again for each new game, so a later sync changes the next
opponent. A source with no matching rated game asks for a custom target.

Most continuation boards have no setup UI and use the saved target directly. If
lookup fails or the source has no rating, they visibly fall back to the saved
custom target (1200 by default). The Analysis page continuation panel shows the
resolved target and lets the player override it or choose full-strength
Stockfish for that continuation; changing strength restarts from the viewed
position.

## Opponent strength

`app/analysis/opponent.py` owns the deterministic move-selection policy.

1. Stockfish returns several evaluated legal root moves. Lower targets request a
   wider candidate pool.
2. Candidate scores are converted to mover-POV win percentages. The policy uses
   a target-dependent softmax over win-percentage loss from the best candidate.
3. A seeded PRNG chooses from the weights. The seed hashes the game seed, FEN,
   target and policy version, so retrying the same request returns the same
   move without storing state.
4. `python-chess` verifies the chosen move before it is returned.

The opponent uses a separate engine pool. It has no access to analysis settings
and never changes the scores used by the visible analysis.

`POLICY_VERSION` is part of the seed and API response. Changing the mapping must
change the version. The current policy (`elo-softmax-v1`) is deliberately
transparent and monotonic under its distribution tests, but it has not been
matched against rated human players. Do not present its numbers as calibrated
Elo equivalents.

## API

`POST /api/engine/opponent-move`

```json
{ "fen": "...", "target_elo": 1240, "seed": "per-game-random-value" }
```

The response contains only the chosen legal move, resulting FEN, clamped target
and policy version. It deliberately does not return an evaluation line; the
analysis sidebar requests that separately.

## Verification

- Unit tests cover legality, repeatability, seed variation, narrower error
  distributions at higher targets, and rejection of finished positions.
- API tests cover stateless retries, request validation and rating selection
  (latest rated, by class, excluding unrated games).
- Frontend tests cover default/time-class/custom resolution, persistence,
  starting a game, keeping full-strength analysis visible, continuation boards
  sharing the setting, and the Analysis page's inline approximate-rating and
  full-strength continuation choices.
