# Sync performance follow-ups — in progress

These notes track the five improvements raised after the first instrumented
backfill (240 games, 72.8 min). Each lands as its own commit.

## 1. Engine throughput — measured, pool default raised

Measured on Apple M1 Pro (10 cores), Stockfish 19 from Homebrew:

- Binary: native arm64, `NEON_DOTPROD`, clang on Apple — **not** emulated and
  not missing SIMD. There is no SSE/PEXT on ARM; NEON is the equivalent.
- `Threads=1`, `Hash=128 MB`, depth 16, MultiPV 2.
- Single position: ~0.7–0.9 s, ~240k nodes, **~330–690 kNPS**.
- The cost is the engine itself (depth 16 + MultiPV 2 on the Stockfish 19 net),
  not Python: the worker process stays around 1% CPU while two engines saturate
  two cores.

Pool scaling (`make bench-engine --positions 6 --pool 1,2,4,6`):

| pool | wall | per position | throughput | speedup |
| ---- | ---- | ------------ | ---------- | ------- |
| 1    | 5.04s | 0.840s | 1.19 pos/s | 1.00x |
| 2    | 2.49s | 0.415s | 2.41 pos/s | 2.03x |
| 4    | 1.40s | 0.233s | 4.29 pos/s | 3.60x |
| 6    | 1.57s | 0.262s | 3.82 pos/s | 3.21x |

So the old default of 2 engines left most of the machine idle. The default is
now `min(4, cpu_count / 2)`, still env-overridable with `ENGINE_POOL_SIZE`.
Expected effect on a 200-game backfill: roughly 2x faster analysis wall time
(≈35 min instead of ≈73 min) with the same evals.

`make bench-engine` re-runs the measurement (latency, throughput and kNPS) on
any machine.

## 2. Bounded analysis backlog

Failed jobs 8/9 left ~200 ingested games behind. `max_games` only caps *ingest*,
so the next sync tried to analyse all of them in one job (72.8 min). Analysis is
now capped per sync:

- `SYNC_MAX_ANALYSIS_GAMES` (default 100, `0` = unlimited) or a per-job
  `max_analysis_games` payload override.
- Candidates are selected **newest first**, so a capped sync still brings the
  dashboard up to date; older games drain over later syncs.
- `analysis.backlog`, `analysis.candidates` and `analysis.deferred` counters in
  `jobs.timings` make the remaining work visible; the worker log also says how
  many games were deferred.
- The progress fraction still runs 15–70% for the games it does analyse, so a
  capped job reports "done" with a non-empty backlog — check the counters, not
  just the status.
