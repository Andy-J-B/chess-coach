"""PostgreSQL-backed job queue (docs/07 §A).

`SELECT ... FOR UPDATE SKIP LOCKED` is the only coordination primitive; no
Redis in the MVP. All functions take an explicit session so tests and workers
can control transaction boundaries.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Job

ACTIVE_STATUSES = ("queued", "running")


def enqueue(
    session: Session,
    kind: str,
    payload: dict[str, Any] | None = None,
    user_id: int | None = None,
) -> int:
    job = Job(kind=kind, payload=payload or {}, user_id=user_id, status="queued")
    session.add(job)
    session.flush()
    return job.id


def enqueue_single_flight(
    session: Session,
    kind: str,
    payload: dict[str, Any] | None = None,
    user_id: int | None = None,
) -> tuple[int, bool]:
    """Return (job_id, created). Reuse a queued/running job of the same kind.

    This is best-effort: the server is single-writer for a user's sync job in
    practice. A partial unique index can harden it later.
    """

    if user_id is not None:
        existing = session.scalar(
            select(Job)
            .where(
                Job.user_id == user_id,
                Job.kind == kind,
                Job.status.in_(ACTIVE_STATUSES),
            )
            .order_by(Job.id)
            .limit(1)
        )
        if existing is not None:
            return existing.id, False
    return enqueue(session, kind, payload, user_id), True


def claim_next(session: Session, worker_id: str) -> Job | None:
    """Atomically take the oldest queued job; concurrent workers never overlap."""

    job = session.scalar(
        select(Job)
        .where(Job.status == "queued")
        .order_by(Job.created_at, Job.id)
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    if job is None:
        return None
    job.status = "running"
    job.started_at = datetime.now(UTC)
    job.heartbeat_at = job.started_at
    job.locked_by = worker_id
    job.attempts += 1
    job.stage = "starting"
    session.flush()
    return job


def update_progress(session: Session, job_id: int, stage: str, progress: float) -> None:
    job = session.get(Job, job_id)
    if job is None:
        return
    job.stage = stage
    job.progress = max(0.0, min(1.0, float(progress)))
    job.heartbeat_at = datetime.now(UTC)
    session.flush()


def complete(
    session: Session,
    job_id: int,
    warnings: list[str] | None = None,
    *,
    timings: dict[str, Any] | None = None,
) -> None:
    job = session.get(Job, job_id)
    if job is None:
        return
    job.status = "done"
    job.progress = 1.0
    job.stage = "done"
    job.finished_at = datetime.now(UTC)
    job.locked_by = None
    job.error = json.dumps(warnings) if warnings else None
    if timings is not None:
        job.timings = timings
    session.flush()


def fail(
    session: Session,
    job_id: int,
    error: str,
    *,
    timings: dict[str, Any] | None = None,
) -> None:
    job = session.get(Job, job_id)
    if job is None:
        return
    job.status = "failed"
    job.error = error[:4000]
    job.finished_at = datetime.now(UTC)
    job.locked_by = None
    if timings is not None:
        job.timings = timings
    session.flush()


def requeue_stale(session: Session, timeout_s: int, max_attempts: int = 3) -> int:
    """Requeue running jobs whose worker stopped reporting progress.

    ``timeout_s`` is measured from the last heartbeat (falling back to
    ``started_at`` for rows created before heartbeats existed), so a long job
    that keeps advancing is never mistaken for a dead worker.
    """

    cutoff = datetime.now(UTC) - timedelta(seconds=timeout_s)
    last_seen = func.coalesce(Job.heartbeat_at, Job.started_at)
    stale = list(
        session.scalars(
            select(Job)
            .where(Job.status == "running", Job.started_at.is_not(None), last_seen < cutoff)
            .with_for_update(skip_locked=True)
        )
    )
    for job in stale:
        if job.attempts >= max_attempts:
            job.status = "failed"
            job.error = f"worker timeout after {job.attempts} attempts"
            job.finished_at = datetime.now(UTC)
            job.locked_by = None
        else:
            job.status = "queued"
            job.stage = "requeued"
            job.started_at = None
            job.heartbeat_at = None
            job.locked_by = None
    if stale:
        session.flush()
    return len(stale)
