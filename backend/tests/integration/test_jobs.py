"""Job queue concurrency, recovery and pipeline orchestration (docs/07 §A)."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from app.core.timing import Timings
from app.db.models import Job, User
from app.ingestion.service import IngestResult
from app.jobs import pipeline
from app.jobs.queue import claim_next, complete, enqueue, fail, requeue_stale
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

pytestmark = pytest.mark.integration


def _factory(engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)


def test_claim_next_never_double_claims(engine) -> None:
    factory = _factory(engine)
    kind = "test-concurrent-noop"
    with factory() as session:
        ids = [enqueue(session, kind, {"n": index}) for index in range(8)]
        session.commit()

    barrier = threading.Barrier(4)

    def worker() -> int | None:
        with factory() as session:
            barrier.wait(timeout=5)
            job = claim_next(session, "worker")
            session.commit()
            return job.id if job is not None else None

    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            claimed = [
                future.result(timeout=10) for future in [pool.submit(worker) for _ in range(4)]
            ]
        assert sorted(claimed) == sorted(ids[:4])
    finally:
        with factory() as session:
            session.execute(delete(Job).where(Job.kind == kind))
            session.commit()


def test_requeue_stale_job_and_exhaust_attempts(engine) -> None:
    factory = _factory(engine)
    kind = "test-stale-noop"
    with factory() as session:
        stale = Job(
            kind=kind,
            payload={},
            status="running",
            started_at=datetime.now(UTC) - timedelta(hours=1),
            attempts=1,
            locked_by="dead-worker",
        )
        exhausted = Job(
            kind=kind,
            payload={},
            status="running",
            started_at=datetime.now(UTC) - timedelta(hours=1),
            attempts=3,
            locked_by="dead-worker",
        )
        session.add_all([stale, exhausted])
        session.commit()
        stale_id, exhausted_id = stale.id, exhausted.id

    try:
        with factory() as session:
            assert requeue_stale(session, timeout_s=60, max_attempts=3) == 2
            session.commit()

        with factory() as session:
            assert session.get(Job, stale_id).status == "queued"
            assert session.get(Job, stale_id).started_at is None
            dead = session.get(Job, exhausted_id)
            assert dead.status == "failed"
            assert "timeout" in (dead.error or "")
    finally:
        with factory() as session:
            session.execute(delete(Job).where(Job.kind == kind))
            session.commit()


def test_requeue_stale_uses_the_last_heartbeat(engine) -> None:
    factory = _factory(engine)
    kind = "test-heartbeat-noop"
    old_start = datetime.now(UTC) - timedelta(hours=1)
    with factory() as session:
        beating = Job(
            kind=kind,
            payload={},
            status="running",
            started_at=old_start,
            heartbeat_at=datetime.now(UTC) - timedelta(seconds=5),
            attempts=1,
            locked_by="alive-worker",
        )
        silent = Job(
            kind=kind,
            payload={},
            status="running",
            started_at=old_start,
            heartbeat_at=datetime.now(UTC) - timedelta(hours=1),
            attempts=1,
            locked_by="dead-worker",
        )
        session.add_all([beating, silent])
        session.commit()
        beating_id, silent_id = beating.id, silent.id

    try:
        with factory() as session:
            assert requeue_stale(session, timeout_s=60, max_attempts=3) == 1
            session.commit()
        with factory() as session:
            assert session.get(Job, beating_id).status == "running"
            assert session.get(Job, silent_id).status == "queued"
    finally:
        with factory() as session:
            session.execute(delete(Job).where(Job.kind == kind))
            session.commit()


def test_update_progress_bumps_the_heartbeat(db, user) -> None:
    from app.jobs.queue import update_progress

    old = datetime.now(UTC) - timedelta(minutes=10)
    job = Job(
        kind="sync_user",
        payload={},
        user_id=user.id,
        status="running",
        started_at=old,
        heartbeat_at=old,
    )
    db.add(job)
    db.flush()

    update_progress(db, job.id, "analysis", 0.5)
    assert job.heartbeat_at is not None
    assert job.heartbeat_at > old
    assert job.stage == "analysis"


def test_sync_pipeline_with_stubbed_stages(db, user, monkeypatch) -> None:
    assert user.chesscom_username == "testuser"
    job = Job(
        kind="sync_user",
        payload={"username": "testuser", "max_games": 5, "months": 1},
        user_id=user.id,
    )
    db.add(job)
    db.flush()

    stages: list[str] = []

    def fake_ingest(session: Session, payload: dict) -> IngestResult:
        stages.append("ingest")
        return IngestResult(games_fetched=1, months_scanned=1)

    def fake_tagging(session: Session, user_id: int, warnings: list[str], job_id: int) -> None:
        stages.append("tagging")

    def fake_optional(module: str, function: str, warnings: list[str], *args, **kwargs):
        stages.append(f"{module}.{function}")
        return None

    monkeypatch.setattr(pipeline, "_stage_ingest", fake_ingest)
    monkeypatch.setattr(pipeline, "_stage_tagging", fake_tagging)
    monkeypatch.setattr(pipeline, "_run_optional", fake_optional)

    timings = Timings()
    warnings = pipeline.run_job(db, job, timings=timings)
    assert warnings == []
    assert stages == [
        "ingest",
        "tagging",
        "app.scoring.service.run",
        "app.scenarios.generator.generate",
    ]
    assert job.user_id == user.id
    assert job.progress == pytest.approx(0.99)
    assert job.stage == "scenarios"

    recorded = timings.as_dict()
    assert "stage.ingest" in recorded["durations_s"]
    assert "stage.analysis" in recorded["durations_s"]
    assert "stage.tagging" in recorded["durations_s"]
    assert "stage.scoring" in recorded["durations_s"]
    assert "stage.scenarios" in recorded["durations_s"]
    assert "job.total" in recorded["durations_s"]

    complete(db, job.id)
    assert job.status == "done"
    assert job.progress == 1.0


def test_sync_pipeline_caps_analysis_to_newest_games(db, user, monkeypatch) -> None:
    from app.db.models import Game

    games = []
    for index, day in enumerate((1, 2, 3), start=1):
        game = Game(
            user_id=user.id,
            chesscom_uuid=f"cap-{index}",
            pgn="",
            user_color="white",
            ingest_status="ingested",
            end_time=datetime(2026, 1, day, tzinfo=UTC),
        )
        db.add(game)
        games.append(game)
    db.flush()

    job = Job(
        kind="sync_user",
        payload={"username": "testuser", "max_analysis_games": 2},
        user_id=user.id,
    )
    db.add(job)
    db.flush()

    analysed: list[list[int]] = []

    def fake_analysis(
        session: Session, user_id: int, game_ids: list[int], depth: int | None, job_id: int
    ) -> None:
        analysed.append(list(game_ids))

    monkeypatch.setattr(
        pipeline,
        "_stage_ingest",
        lambda session, payload: IngestResult(games_fetched=0, months_scanned=1),
    )
    monkeypatch.setattr(pipeline, "_stage_analysis", fake_analysis)
    monkeypatch.setattr(pipeline, "_stage_tagging", lambda *args, **kwargs: None)
    monkeypatch.setattr(pipeline, "_run_optional", lambda *args, **kwargs: None)

    timings = Timings()
    pipeline.run_job(db, job, timings=timings)

    assert analysed == [[games[2].id, games[1].id]]
    recorded = timings.as_dict()
    assert recorded["counts"]["analysis.backlog"] == 3
    assert recorded["counts"]["analysis.candidates"] == 2
    assert recorded["counts"]["analysis.deferred"] == 1
    assert recorded["meta"]["analysis.limit"] == 2


def test_sync_pipeline_requires_username(db) -> None:
    job = Job(kind="sync_user", payload={})
    db.add(job)
    db.flush()
    with pytest.raises(ValueError, match="username"):
        pipeline.run_job(db, job)


def test_unknown_job_kind_fails(db) -> None:
    job = Job(kind="mystery", payload={})
    db.add(job)
    db.flush()
    with pytest.raises(ValueError, match="unknown job kind"):
        pipeline.run_job(db, job)


def test_fail_records_error(db, user) -> None:
    job = Job(kind="reanalyze_game", payload={"game_id": 1}, user_id=user.id)
    db.add(job)
    db.flush()
    fail(db, job.id, "boom", timings={"durations_s": {"work": 1.0}})
    assert job.status == "failed"
    assert job.error == "boom"
    assert job.finished_at is not None
    assert job.timings == {"durations_s": {"work": 1.0}}


def test_complete_records_timings(db, user) -> None:
    job = Job(kind="sync_user", payload={}, user_id=user.id)
    db.add(job)
    db.flush()
    complete(db, job.id, timings={"durations_s": {"work": 2.0}})
    assert job.status == "done"
    assert job.timings == {"durations_s": {"work": 2.0}}


def test_enqueue_single_flight(engine) -> None:
    from app.jobs.queue import enqueue_single_flight

    factory = _factory(engine)
    with factory() as session:
        user = User(chesscom_username="single-flight")
        session.add(user)
        session.flush()
        first, created = enqueue_single_flight(session, "test-noop", {}, user.id)
        second, created_again = enqueue_single_flight(session, "test-noop", {}, user.id)
        session.commit()
        assert created is True
        assert created_again is False
        assert first == second
        session.execute(delete(Job).where(Job.kind == "test-noop"))
        session.commit()


def test_jobs_are_committed_in_creation_order(engine) -> None:
    factory = _factory(engine)
    kind = "test-order-noop"
    with factory() as session:
        ids = [enqueue(session, kind, {"i": i}) for i in range(3)]
        session.commit()
    try:
        with factory() as session:
            first = claim_next(session, "w1")
            session.commit()
            second = claim_next(session, "w2")
            session.commit()
            assert [first.id, second.id] == ids[:2]
            assert (
                session.scalar(select(Job).where(Job.id == ids[2], Job.status == "queued"))
                is not None
            )
    finally:
        with factory() as session:
            session.execute(delete(Job).where(Job.kind == kind))
            session.commit()


def test_worker_processes_sync_job_to_done(engine, monkeypatch) -> None:
    from app.jobs import worker

    factory = _factory(engine)
    kind = "sync_user"
    with factory() as session:
        owner = User(chesscom_username="worker-sync")
        session.add(owner)
        session.commit()
        session.refresh(owner)
        owner_id = owner.id
        job_id = enqueue(session, kind, {"username": "worker-sync"}, owner_id)
        session.commit()

    progress: list[tuple[str, float]] = []
    real_update = pipeline.update_progress

    def recording_update(session: Session, target: int, stage: str, fraction: float) -> None:
        progress.append((stage, fraction))
        real_update(session, target, stage, fraction)

    monkeypatch.setattr(pipeline, "update_progress", recording_update)
    monkeypatch.setattr(
        pipeline,
        "_stage_ingest",
        lambda session, payload: IngestResult(games_fetched=0, months_scanned=1),
    )
    monkeypatch.setattr(pipeline, "_stage_tagging", lambda *args, **kwargs: None)
    monkeypatch.setattr(pipeline, "_run_optional", lambda *args, **kwargs: None)
    monkeypatch.setattr(worker, "SessionLocal", factory)

    try:
        assert worker.run_once("test-worker") is True
        with factory() as session:
            job = session.get(Job, job_id)
            assert job is not None
            assert job.status == "done"
            assert job.progress == 1.0
            assert job.stage == "done"
            assert job.attempts == 1
            assert job.locked_by is None
            assert job.timings is not None
            assert "stage.ingest" in job.timings["durations_s"]
            assert "stage.scenarios" in job.timings["durations_s"]
            assert job.timings["meta"]["kind"] == "sync_user"
        fractions = [fraction for _stage, fraction in progress]
        assert fractions == sorted(fractions)
        assert progress[-1] == ("scenarios", 0.99)
        assert worker.run_once("test-worker") is False
    finally:
        with factory() as session:
            session.execute(delete(Job).where(Job.id == job_id))
            session.commit()
