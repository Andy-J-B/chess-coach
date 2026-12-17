"""Drop stored timing payloads from old finished jobs.

`jobs.timings` is large JSONB and only useful while diagnosing recent runs.
Pruning keeps job status/error history but frees the timing payloads.

Usage:
    python -m scripts.prune_job_timings --days 30
    python -m scripts.prune_job_timings --days 30 --dry-run
    make prune-timings ARGS="--days 30"
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime, timedelta

from app.db.models import Job
from app.db.session import SessionLocal
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session


def prune(session: Session, older_than_days: int, *, dry_run: bool = False) -> tuple[int, int]:
    """Clear timings on finished jobs older than the cutoff.

    Returns ``(jobs_affected, bytes_freed)`` where bytes are the current
    PostgreSQL on-disk size of the timing payloads.
    """

    if older_than_days < 0:
        raise ValueError("older_than_days must be >= 0")
    cutoff = datetime.now(UTC) - timedelta(days=older_than_days)
    condition = (
        Job.timings.is_not(None),
        Job.status.in_(("done", "failed")),
        Job.finished_at.is_not(None),
        Job.finished_at < cutoff,
    )
    jobs, size = session.execute(
        select(
            func.count(Job.id), func.coalesce(func.sum(func.pg_column_size(Job.timings)), 0)
        ).where(*condition)
    ).one()
    if dry_run or not jobs:
        return int(jobs), int(size)
    session.execute(update(Job).where(*condition).values(timings=None))
    session.flush()
    session.expire_all()
    return int(jobs), int(size)


def main() -> None:
    parser = argparse.ArgumentParser(description="Prune jobs.timings for old finished jobs.")
    parser.add_argument(
        "--days", type=int, default=30, help="keep timings newer than this many days (default 30)"
    )
    parser.add_argument("--dry-run", action="store_true", help="report what would be pruned")
    args = parser.parse_args()

    with SessionLocal() as session:
        jobs, size = prune(session, args.days, dry_run=args.dry_run)
        if not args.dry_run:
            session.commit()

    verb = "would prune" if args.dry_run else "pruned"
    print(f"{verb} timings for {jobs} job(s), reclaiming ~{size / 1024 / 1024:.1f} MB")


if __name__ == "__main__":
    main()
