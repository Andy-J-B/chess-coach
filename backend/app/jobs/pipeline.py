"""Sync pipeline orchestration (docs/07 §A).

Stages are deliberately separated into small module-level functions so tests can
stub them. Every stage is idempotent; a single game failure becomes a warning,
while infrastructure errors fail the whole job.
"""

from __future__ import annotations

import asyncio
import importlib
import logging
from collections.abc import Callable
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analysis.move_analyzer import run as analyse_games
from app.core.config import settings
from app.core.errors import AppError
from app.core.timing import Timings, collect, incr, set_meta, timed
from app.db.models import Game, Job
from app.db.repositories import get_user
from app.ingestion.service import IngestResult, ingest_recent
from app.jobs.queue import update_progress
from app.tagging.tagger import tag_game
from app.tagging.weakness import run as aggregate_weaknesses

logger = logging.getLogger(__name__)

SYNC_PROGRESS = {"ingest": 0.15, "analysis": 0.70, "tagging": 0.80, "scoring": 0.90}


def run_job(
    session: Session,
    job: Job,
    *,
    warnings: list[str] | None = None,
    timings: Timings | None = None,
) -> list[str]:
    """Dispatch a claimed job. Returns warnings collected from partial failures."""

    warnings = warnings or []
    handlers: dict[str, Callable[[Session, Job, list[str]], None]] = {
        "sync_user": _sync_user,
        "reanalyze_game": _reanalyze_game,
        "generate_scenarios": _generate_scenarios,
    }
    handler = handlers.get(job.kind)
    if handler is None:
        raise ValueError(f"unknown job kind: {job.kind!r}")
    with collect(timings) as collector:
        collector.set("job_id", job.id)
        collector.set("kind", job.kind)
        with timed("job.total"):
            handler(session, job, warnings)
    return warnings


def _progress(session: Session, job_id: int, stage: str, fraction: float) -> None:
    update_progress(session, job_id, stage, fraction)
    with timed("db.commit"):
        session.commit()


def _sync_user(session: Session, job: Job, warnings: list[str]) -> None:
    payload = dict(job.payload or {})
    username = str(payload.get("username", "")).strip().lower()
    if not username:
        raise ValueError("sync_user payload requires a username")
    job_id = job.id

    with timed("stage.ingest"):
        _progress(session, job_id, "ingest", 0.01)
        result = _stage_ingest(session, payload)
        warnings.extend(result.errors)
        with timed("db.commit"):
            session.commit()

        user = get_user(session, username)
        if user is None:
            raise ValueError(f"user {username!r} disappeared during ingestion")
        job.user_id = user.id
        session.flush()
        _progress(session, job_id, "ingest", SYNC_PROGRESS["ingest"])

    with timed("stage.analysis"):
        limit = _analysis_limit(payload)
        candidates, backlog = _analysis_candidates(session, user.id, limit)
        incr("analysis.backlog", backlog)
        incr("analysis.candidates", len(candidates))
        set_meta("analysis.backlog", backlog)
        set_meta("analysis.limit", limit if limit > 0 else "unlimited")
        if backlog > len(candidates):
            deferred = backlog - len(candidates)
            incr("analysis.deferred", deferred)
            logger.info(
                "Analysis capped at %s of %s ingested games for user %s; "
                "%s deferred to a later sync",
                len(candidates),
                backlog,
                user.id,
                deferred,
            )
        if candidates:
            _stage_analysis(session, user.id, candidates, payload.get("depth"), job_id)
        _progress(session, job_id, "analysis", SYNC_PROGRESS["analysis"])

    with timed("stage.tagging"):
        _stage_tagging(session, user.id, warnings, job_id)
        _progress(session, job_id, "tagging", SYNC_PROGRESS["tagging"])

    analysed = _games_with_status(session, user.id, "analyzed", "tagged")
    with timed("stage.scoring"):
        _run_optional(
            "app.scoring.service",
            "run",
            warnings,
            session,
            user.id,
            analysed,
        )
        _progress(session, job_id, "scoring", SYNC_PROGRESS["scoring"])

    with timed("stage.scenarios"):
        _run_optional(
            "app.scenarios.generator",
            "generate",
            warnings,
            session,
            user.id,
            count=20,
        )
        _progress(session, job_id, "scenarios", 0.99)


def _reanalyze_game(session: Session, job: Job, warnings: list[str]) -> None:
    payload = dict(job.payload or {})
    game_id = int(payload["game_id"])
    game = session.get(Game, game_id)
    if game is None:
        raise ValueError(f"game {game_id} not found")
    user_id = game.user_id
    depth = payload.get("depth")
    job_id = job.id

    with timed("stage.analysis"):
        _progress(session, job_id, "analysis", 0.05)
        _stage_analysis(session, user_id, [game_id], depth, job_id)

    with timed("stage.tagging"):
        _progress(session, job_id, "tagging", 0.75)

        try:
            with timed("tagging.game"):
                tag_game(session, game_id)
            with timed("tagging.weakness"):
                aggregate_weaknesses(session, user_id, [game_id])
            with timed("db.commit"):
                session.commit()
            incr("tagging.games")
        except Exception as exc:
            session.rollback()
            warnings.append(f"tagging game {game_id}: {exc}")
            incr("tagging.failures")
            logger.warning("Tagging failed for game %s: %s", game_id, exc)

        _progress(session, job_id, "tagging", 0.85)

    with timed("stage.scoring"):
        _run_optional("app.scoring.service", "run", warnings, session, user_id, [game_id])
        _progress(session, job_id, "scoring", 0.95)


def _generate_scenarios(session: Session, job: Job, warnings: list[str]) -> None:
    payload = dict(job.payload or {})
    user_id = int(payload["user_id"])
    with timed("stage.scenarios"):
        created = _run_optional(
            "app.scenarios.generator",
            "generate",
            warnings,
            session,
            user_id,
            count=int(payload.get("count", 20)),
            focus_tags=payload.get("focus_tags"),
            focus_key=payload.get("focus_key"),
        )
        job_id = job.id
        _progress(session, job_id, "scenarios", 0.99)
        if isinstance(created, list):
            _progress(session, job_id, f"created:{len(created)}", 0.99)


def _stage_ingest(session: Session, payload: dict[str, Any]) -> IngestResult:
    return asyncio.run(
        ingest_recent(
            session,
            str(payload["username"]),
            max_games=int(payload.get("max_games", 50)),
            max_months=int(payload.get("months", 3)),
            time_classes=payload.get("time_classes"),
        )
    )


def _stage_analysis(
    session: Session,
    user_id: int,
    game_ids: list[int],
    depth: int | None,
    job_id: int,
) -> None:
    total = max(1, len(game_ids))
    low, high = SYNC_PROGRESS["ingest"], SYNC_PROGRESS["analysis"]

    def on_progress(index: int, _total: int) -> None:
        _progress(session, job_id, "analysis", low + (high - low) * (index / total))

    analyse_games(session, user_id, game_ids, depth=depth, progress_cb=on_progress)
    with timed("db.commit"):
        session.commit()


def _stage_tagging(session: Session, user_id: int, warnings: list[str], job_id: int) -> None:
    game_ids = _games_with_status(session, user_id, "analyzed")
    total = max(1, len(game_ids))
    incr("tagging.candidates", len(game_ids))
    for index, game_id in enumerate(game_ids, start=1):
        try:
            with timed("tagging.game"):
                tag_game(session, game_id)
            with timed("db.commit"):
                session.commit()
            incr("tagging.games")
        except Exception as exc:
            session.rollback()
            warnings.append(f"tagging game {game_id}: {exc}")
            incr("tagging.failures")
            logger.warning("Tagging failed for game %s: %s", game_id, exc)
        _progress(
            session,
            job_id,
            "tagging",
            SYNC_PROGRESS["analysis"]
            + (SYNC_PROGRESS["tagging"] - SYNC_PROGRESS["analysis"]) * (index / total),
        )
    try:
        with timed("tagging.weakness"):
            aggregate_weaknesses(session, user_id, game_ids)
        with timed("db.commit"):
            session.commit()
    except Exception as exc:
        session.rollback()
        warnings.append(f"weakness aggregation: {exc}")
        logger.warning("Weakness aggregation failed for user %s: %s", user_id, exc)


def _games_with_status(session: Session, user_id: int, *statuses: str) -> list[int]:
    return list(
        session.scalars(
            select(Game.id)
            .where(Game.user_id == user_id, Game.ingest_status.in_(statuses))
            .order_by(Game.end_time, Game.id)
        )
    )


def _analysis_limit(payload: dict[str, Any]) -> int:
    """Per-job analysis cap; payload overrides SYNC_MAX_ANALYSIS_GAMES."""

    value = payload.get("max_analysis_games")
    if value is None:
        return settings.sync_max_analysis_games
    try:
        return int(value)
    except (TypeError, ValueError):
        return settings.sync_max_analysis_games


def _analysis_candidates(session: Session, user_id: int, limit: int) -> tuple[list[int], int]:
    """Return up to ``limit`` games to analyse and the full ingested backlog.

    Newest-first keeps the dashboard current when the cap is hit; older games
    then drain over later syncs instead of one job running for hours. ``limit``
    of zero or less means no cap.
    """

    condition = (Game.user_id == user_id, Game.ingest_status == "ingested")
    backlog = session.scalar(select(func.count()).select_from(Game).where(*condition)) or 0
    stmt = select(Game.id).where(*condition).order_by(Game.end_time.desc(), Game.id.desc())
    if limit > 0:
        stmt = stmt.limit(limit)
    return list(session.scalars(stmt)), int(backlog)


def _run_optional(
    module_name: str,
    function_name: str,
    warnings: list[str],
    *args: Any,
    **kwargs: Any,
) -> Any | None:
    """Call a stage from a not-yet-landed module without failing the job."""

    try:
        module = importlib.import_module(module_name)
    except ImportError:
        warnings.append(f"{module_name} is not available yet; stage skipped")
        return None
    function = getattr(module, function_name, None)
    if function is None:
        warnings.append(f"{module_name}.{function_name} is not available yet; stage skipped")
        return None
    try:
        result = function(*args, **kwargs)
        return result
    except AppError as exc:
        warnings.append(f"{module_name}.{function_name}: {exc.code}: {exc.detail}")
        return None
    except Exception as exc:
        warnings.append(f"{module_name}.{function_name}: {exc}")
        logger.warning("Optional stage %s.%s failed: %s", module_name, function_name, exc)
        return None
