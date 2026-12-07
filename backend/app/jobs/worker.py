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
    with SessionLocal() as session:
        requeue_stale(
            session,
            settings.job_stale_timeout_s,
            max_attempts=settings.job_max_attempts,
        )
        session.commit()
        job = claim_next(session, worker)
        if job is None:
            session.commit()
            return False
        job_id = job.id
        session.commit()
        try:
            warnings = run_job(session, job)
            complete(session, job_id, warnings)
            session.commit()
        except Exception as exc:
            session.rollback()
            logger.exception("Job %s failed", job_id)
            fail(session, job_id, f"{type(exc).__name__}: {exc}")
            session.commit()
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
