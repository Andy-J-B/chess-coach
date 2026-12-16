"""Print recorded timing breakdowns for background jobs.

Usage:
    python -m scripts.job_timings
    python -m scripts.job_timings --job 10
    make timings ARGS="--job 10"
"""

from __future__ import annotations

import argparse
import json
from typing import Any

from app.db.models import Job
from app.db.session import SessionLocal
from sqlalchemy import select

# timer name -> counter name used to derive a per-item average
AVERAGES = {
    "analysis.game": "analysis.games",
    "analysis.eval_cache": "analysis.games",
    "analysis.apply_moves": "analysis.games",
    "tagging.game": "tagging.games",
    "ingest.game": "ingest.games_fetched",
    "scenario.validate": "scenario.validations",
}


def _fmt(seconds: float) -> str:
    if seconds < 1:
        return f"{seconds * 1000:.0f}ms"
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes, remainder = divmod(seconds, 60)
    if minutes < 60:
        return f"{int(minutes)}m {remainder:.1f}s"
    hours, minutes = divmod(minutes, 60)
    return f"{int(hours)}h {int(minutes)}m {remainder:.0f}s"


def _print_job(job: Job, *, top: int) -> None:
    timings: dict[str, Any] = job.timings or {}
    durations = {name: float(value) for name, value in (timings.get("durations_s") or {}).items()}
    counts = {name: int(value) for name, value in (timings.get("counts") or {}).items()}
    meta = timings.get("meta") or {}
    total = durations.get("job.total", 0.0)

    print(f"job {job.id}  {job.kind}  {job.status}  total {_fmt(total)}")

    stages = {name: value for name, value in durations.items() if name.startswith("stage.")}
    if stages:
        print("  stages:")
        for name, seconds in sorted(stages.items(), key=lambda item: item[1], reverse=True):
            share = f"{100 * seconds / total:5.1f}%" if total else "  n/a"
            print(f"    {name:<28} {_fmt(seconds):>10}  {share}")

    others = {
        name: value
        for name, value in durations.items()
        if not name.startswith("stage.") and name != "job.total"
    }
    if others:
        print("  top timers (inclusive; nested by design):")
        for name, seconds in sorted(others.items(), key=lambda item: item[1], reverse=True)[:top]:
            count_key = AVERAGES.get(name)
            average = ""
            if count_key and counts.get(count_key):
                average = f"  avg {_fmt(seconds / counts[count_key])}"
            print(f"    {name:<28} {_fmt(seconds):>10}{average}")

    if counts:
        print("  counts:")
        for name, value in sorted(counts.items()):
            print(f"    {name:<28} {value:>10}")

    if meta:
        print("  meta:")
        for name, value in sorted(meta.items()):
            print(f"    {name:<28} {value}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Show recorded job timing breakdowns.")
    parser.add_argument("--job", type=int, help="show one job id")
    parser.add_argument("--limit", type=int, default=5, help="number of recent jobs (default 5)")
    parser.add_argument(
        "--top", type=int, default=15, help="number of non-stage timers (default 15)"
    )
    parser.add_argument("--json", action="store_true", help="emit raw JSON")
    args = parser.parse_args()

    with SessionLocal() as session:
        stmt = select(Job).order_by(Job.id.desc())
        stmt = stmt.where(Job.id == args.job) if args.job is not None else stmt.limit(args.limit)
        jobs = list(session.scalars(stmt))

    if not jobs:
        print("no jobs found")
        return

    if args.json:
        for job in reversed(jobs):
            print(
                json.dumps(
                    {
                        "id": job.id,
                        "kind": job.kind,
                        "status": job.status,
                        "timings": job.timings,
                    },
                    sort_keys=True,
                    default=str,
                )
            )
        return

    for job in reversed(jobs):
        if job.timings is None:
            print(
                f"job {job.id}  {job.kind}  {job.status}  "
                "(no timings recorded; pre-instrumentation)"
            )
            continue
        _print_job(job, top=args.top)


if __name__ == "__main__":
    main()
