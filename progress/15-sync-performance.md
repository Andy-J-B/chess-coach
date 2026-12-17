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

Live check through the instrumented worker (two re-analysed games, pool 4):

| job | plies | engine positions | analysis.engine | per position (wall) |
| --- | ----- | ---------------- | --------------- | ------------------- |
| 13  | 79    | 78               | 16.3s           | 0.209s |
| 14  | 86    | 83               | 25.2s           | 0.303s |

Job 10 (pool 2) averaged ~0.51 s per position, so this is the expected ~2x.
Almost all of `analysis.game` is `analysis.engine`; DB load/store and move
application are tens of milliseconds.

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

## 3. Scenario validation cost — measured, no change needed yet

Real job 12 (`generate_scenarios`, count 8, pool 4):

- Total 21.2s: `scenario.validate` 20.5s, of which `scenario.engine` 20.4s.
- 18 validations produced 8 engine positions (10 cache hits), i.e. **~2.5 s per
  depth-18 / MultiPV-3 position** — about 3x an analysis position.
- 211 candidate drafts collapsed to 18 validations; 10 were rejected, 8 created.
- Everything else (profile load, candidate ranking, draft building, persistence)
  is milliseconds.

So drill validation is engine-bound but small: a typical count=20 run is roughly
45 validations / 20–30 engine positions, ~50–75 s against a ~35–70 min analysis
stage — **1–2% of a sync**. Reusing analysis evals is not possible as-is because
validation runs two plies deeper with MultiPV 3, so the cache keys differ by
design.

Decision: leave it lazy-free and synchronous. Revisit only if the drill count
grows a lot, validation depth increases, or syncs become analysis-cheap. The
next available win, if it ever matters, is to collect all draft FENs first and
run one `EvalCache.get_or_compute` batch (currently each validation computes its
own 1–2 positions, so a pool of 4 is mostly idle in this stage), then validate
from cache.

## 4. Stale-timeout hazard — replaced start-time timeout with a heartbeat

`requeue_stale` used `started_at`, so any job running longer than
`JOB_STALE_TIMEOUT_S` (300 s) looked dead. Starting a second worker during a
long sync could requeue and double-run the analysis.

- `jobs.heartbeat_at` (migration 0005) is set on claim and bumped by every
  `update_progress` call, which the pipeline already makes per game and per
  stage.
- `requeue_stale` now compares the last heartbeat (falling back to `started_at`
  for pre-migration rows), so a progressing job is never stolen.
- A crashed worker stops heartbeating and is still requeued after the timeout.
- Migration backfills `heartbeat_at = started_at` for in-flight jobs.

Remaining caveat: a single stage that produces no progress updates for longer
than the timeout could still be seen as stale. Current worst cases are ingest
(bounded by `max_games` and HTTP timeouts) and scenario validation (~1 min), both
well under 300 s. If a future stage can run longer without reporting, add a
periodic heartbeat rather than raising the timeout.

## 5. Timings retention

`jobs.timings` grows with every run. `scripts/prune_job_timings.py` clears the
payload on finished jobs older than `--days` (default 30) while keeping the job
row, status and error for history:

```bash
make prune-timings ARGS="--days 30 --dry-run"
make prune-timings ARGS="--days 30"
```

It reports how many jobs and roughly how many MB would be freed; only
`done`/`failed` jobs with a `finished_at` are touched, so a running job is never
pruned mid-flight. Schedule it weekly (cron or launchd) if the table matters;
nothing runs it automatically.
