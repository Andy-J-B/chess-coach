"""Background worker loop (docs/07 §A).

Run with `python -m app.jobs.worker`. Polls the DB, recovers stale jobs, and
shuts down gracefully on SIGTERM/SIGINT.
"""

from __future__ import annotations

import logging
import os
import signal
import socket
import time
from types import FrameType

from app.core.config import settings
from app.core.timing import Timings, collect, timed
from app.db.session import SessionLocal
from app.jobs.pipeline import run_job
from app.jobs.queue import claim_next, complete, fail, requeue_stale

logger = logging.getLogger(__name__)

_STOP = False


def _handle_signal(signum: int, frame: FrameType | None) -> None:
    global _STOP
    logger.info("Received signal %s; finishing the current job then stopping", signum)
    _STOP = True


def worker_id() -> str:
    return f"{socket.gethostname()}:{os.getpid()}"


def run_once(worker: str | None = None) -> bool:
    """Claim and execute at most one job. Returns True if a job was processed."""

    worker = worker or worker_id()
    timings = Timings()
    with collect(timings), SessionLocal() as session:
        with timed("worker.requeue_stale"):
            requeue_stale(
                session,
                settings.job_stale_timeout_s,
                max_attempts=settings.job_max_attempts,
            )
        with timed("worker.commit"):
            session.commit()
        with timed("worker.claim"):
            job = claim_next(session, worker)
        if job is None:
            with timed("worker.commit"):
                session.commit()
            return False
        job_id = job.id
        timings.set("job_id", job_id)
        timings.set("kind", job.kind)
        timings.set("attempts", job.attempts)
        timings.set("worker", worker)
        if job.created_at is not None and job.started_at is not None:
            timings.set(
                "queue_wait_s",
                round((job.started_at - job.created_at).total_seconds(), 3),
            )
        cfg = settings.analysis
        timings.set("engine.depth", cfg.depth)
        timings.set("engine.multipv", cfg.multipv)
        timings.set("engine.threads", cfg.threads)
        timings.set("engine.hash_mb", cfg.hash_mb)
        timings.set("engine.pool_size", cfg.pool_size)
        with timed("worker.commit"):
            session.commit()
        try:
            with timed("worker.run_job"):
                warnings = run_job(session, job, timings=timings)
            with timed("worker.complete"):
                complete(session, job_id, warnings, timings=timings.as_dict())
            with timed("worker.commit"):
                session.commit()
        except Exception as exc:
            session.rollback()
            logger.exception("Job %s failed", job_id)
            with timed("worker.fail"):
                fail(
                    session,
                    job_id,
                    f"{type(exc).__name__}: {exc}",
                    timings=timings.as_dict(),
                )
            with timed("worker.commit"):
                session.commit()
    logger.info("job_timing %s", timings.summary())
    return True


def main() -> None:
    logging.basicConfig(level=settings.log_level)
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)
    worker = worker_id()
    logger.info("Worker %s started", worker)
    while not _STOP:
        processed = run_once(worker)
        if not processed:
            time.sleep(settings.job_poll_interval_s)
    logger.info("Worker %s stopped", worker)


if __name__ == "__main__":
    main()
