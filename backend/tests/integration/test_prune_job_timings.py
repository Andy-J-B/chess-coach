from datetime import UTC, datetime, timedelta

import pytest
from app.db.models import Job
from scripts.prune_job_timings import prune

pytestmark = pytest.mark.integration


def _job(user_id: int, *, status: str, finished: datetime | None, timings: dict | None) -> Job:
    return Job(
        kind="sync_user",
        payload={},
        user_id=user_id,
        status=status,
        finished_at=finished,
        timings=timings,
    )


def test_prune_clears_only_old_finished_timings(db, user) -> None:
    old = datetime.now(UTC) - timedelta(days=60)
    recent = datetime.now(UTC) - timedelta(days=1)
    timings = {"durations_s": {"job.total": 1.0}}

    stale = _job(user.id, status="done", finished=old, timings=timings)
    fresh = _job(user.id, status="done", finished=recent, timings=timings)
    running = _job(user.id, status="running", finished=None, timings=timings)
    db.add_all([stale, fresh, running])
    db.flush()

    jobs, size = prune(db, 30, dry_run=True)
    assert jobs == 1
    assert size > 0
    assert stale.timings is not None

    jobs, _size = prune(db, 30)
    assert jobs == 1
    assert stale.timings is None
    assert fresh.timings == timings
    assert running.timings == timings


def test_prune_rejects_negative_days(db) -> None:
    with pytest.raises(ValueError):
        prune(db, -1)
