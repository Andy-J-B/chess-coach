"""User-scoped resources: sync, games, skills, weaknesses, summary, drills."""

from __future__ import annotations

import importlib
from datetime import UTC, datetime
from typing import Any, cast

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from app.api.deps import SyncRateLimiter, decode_cursor, encode_cursor, require_user
from app.api.fallbacks import profile_summary
from app.api.schemas import (
    GameList,
    ProfileSummaryResponse,
    ScenarioGenerateRequest,
    ScenarioGenerateResponse,
    ScenarioPublic,
    SkillsResponse,
    SyncRequest,
    SyncResponse,
    WeaknessesResponse,
)
from app.api.serialize import game_summary
from app.core.config import settings
from app.core.types import (
    CoachExplanation,
    Color,
    ScenarioGoal,
    ScenarioType,
    SkillDimensionScore,
)
from app.db.models import Game, Scenario, ScenarioAttempt, SkillScore, User
from app.db.repositories import get_or_create_user
from app.db.session import get_session
from app.jobs.queue import enqueue_single_flight
from app.tagging.weakness import compute_profile, load_profile

router = APIRouter(tags=["users"])

limiter = SyncRateLimiter(settings.sync_rate_limit_per_hour)


def _user(session: Session, username: str) -> User:
    return require_user(session, username)


@router.post(
    "/users/{username}/sync",
    response_model=SyncResponse,
    status_code=202,
)
def sync_user(
    username: str,
    request: Request,
    body: SyncRequest | None = None,
    session: Session = Depends(get_session),
) -> SyncResponse:
    limiter.check(request)
    body = body or SyncRequest()
    user = get_or_create_user(session, username)
    payload = {
        "username": user.chesscom_username,
        "max_games": body.max_games,
        "months": body.months,
        "time_classes": body.time_classes,
    }
    job_id, _created = enqueue_single_flight(session, "sync_user", payload, user_id=user.id)
    session.flush()
    return SyncResponse(job_id=job_id)


@router.get("/users/{username}/games", response_model=GameList)
def list_games(
    username: str,
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = None,
    time_class: str | None = None,
    result: str | None = None,
    session: Session = Depends(get_session),
) -> GameList:
    user = _user(session, username)
    stmt = select(Game).where(Game.user_id == user.id, Game.end_time.is_not(None))
    if time_class:
        stmt = stmt.where(Game.time_class == time_class)
    if result:
        stmt = stmt.where(Game.user_result == result)
    if cursor:
        end_time, game_id = decode_cursor(cursor)
        stmt = stmt.where(tuple_(Game.end_time, Game.id) < tuple_(end_time, game_id))
    stmt = stmt.order_by(Game.end_time.desc(), Game.id.desc()).limit(limit + 1)
    rows = list(session.scalars(stmt))
    has_more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = (
        encode_cursor(rows[-1].end_time, rows[-1].id)  # type: ignore[arg-type]
        if has_more and rows
        else None
    )
    return GameList(items=[game_summary(game) for game in rows], next_cursor=next_cursor)


@router.get("/users/{username}/skills", response_model=SkillsResponse)
def skills(
    response: Response,
    username: str,
    scope: str = "all",
    session: Session = Depends(get_session),
) -> SkillsResponse:
    user = _user(session, username)
    row = session.scalar(
        select(SkillScore)
        .where(SkillScore.user_id == user.id, SkillScore.scope_key == scope)
        .order_by(SkillScore.computed_at.desc())
        .limit(1)
    )
    response.headers["Cache-Control"] = "private, max-age=60"
    if row is None:
        return SkillsResponse(scope=scope, dimensions=[])
    return SkillsResponse(
        scope=scope,
        computed_at=row.computed_at,
        window_games=row.window_games,
        dimensions=[SkillDimensionScore.model_validate(item) for item in row.dimensions],
    )


@router.get("/users/{username}/weaknesses", response_model=WeaknessesResponse)
def weaknesses(
    response: Response,
    username: str,
    scope: str = "all",
    session: Session = Depends(get_session),
) -> WeaknessesResponse:
    user = _user(session, username)
    items = load_profile(session, user.id, scope)
    if not items:
        items = compute_profile(session, user.id, scope)
    response.headers["Cache-Control"] = "private, max-age=60"
    return WeaknessesResponse(scope=scope, items=items)


@router.get("/users/{username}/summary", response_model=ProfileSummaryResponse)
def summary(
    username: str,
    session: Session = Depends(get_session),
) -> ProfileSummaryResponse:
    user = _user(session, username)
    explanation = _coach_profile_summary(session, user)
    return ProfileSummaryResponse(summary=explanation)


@router.post(
    "/users/{username}/scenarios/generate",
    response_model=ScenarioGenerateResponse,
)
def generate_scenarios(
    username: str,
    body: ScenarioGenerateRequest | None = None,
    session: Session = Depends(get_session),
) -> ScenarioGenerateResponse:
    user = _user(session, username)
    body = body or ScenarioGenerateRequest()
    created = _generate(user, session, body.count, body.focus_tags)
    return ScenarioGenerateResponse(created=created)


@router.get("/users/{username}/scenarios/queue", response_model=list[ScenarioPublic])
def scenario_queue(
    username: str,
    limit: int = Query(default=10, ge=1, le=50),
    session: Session = Depends(get_session),
) -> list[ScenarioPublic]:
    user = _user(session, username)
    rows = list(
        session.scalars(
            select(Scenario)
            .where(Scenario.user_id == user.id)
            .order_by(Scenario.created_at.desc(), Scenario.id.desc())
            .limit(max(limit * 4, limit))
        )
    )
    latest: dict[int, ScenarioAttempt] = {}
    if rows:
        attempts = session.scalars(
            select(ScenarioAttempt)
            .where(ScenarioAttempt.scenario_id.in_([row.id for row in rows]))
            .order_by(ScenarioAttempt.attempted_at.desc(), ScenarioAttempt.id.desc())
        )
        for attempt in attempts:
            latest.setdefault(attempt.scenario_id, attempt)

    def due_key(row: Scenario) -> tuple[datetime, int]:
        attempt = latest.get(row.id)
        return (
            attempt.due_at if attempt and attempt.due_at else datetime.min.replace(tzinfo=UTC),
            row.id,
        )

    rows.sort(key=due_key)
    return [_public_scenario(row) for row in rows[:limit]]


def _coach_profile_summary(session: Session, user: User) -> CoachExplanation:
    try:
        module = importlib.import_module("app.coach.explainer")
        explain = getattr(module, "explain_profile", None)
        if explain is not None:
            result = explain(session, user)
            return (
                result
                if isinstance(result, CoachExplanation)
                else CoachExplanation.model_validate(result)
            )
    except ImportError:
        pass
    except Exception:
        pass
    return profile_summary(session, user)


def _generate(
    user: User,
    session: Session,
    count: int,
    focus_tags: list[str] | None,
) -> int:
    try:
        module = importlib.import_module("app.scenarios.generator")
    except ImportError:
        return 0
    generate = getattr(module, "generate", None)
    if generate is None:
        return 0
    result: Any = generate(session, user.id, count=count, focus_tags=focus_tags)
    if isinstance(result, int):
        return result
    if isinstance(result, list):
        return len(result)
    return 0


def _public_scenario(row: Scenario) -> ScenarioPublic:
    return ScenarioPublic(
        id=row.id,
        fen=row.fen,
        side_to_move=cast(Color, row.side_to_move),
        scenario_type=cast(ScenarioType, row.scenario_type),
        goal=ScenarioGoal(row.goal),
        theme_tags=list(row.theme_tags or []),
        difficulty=row.difficulty,
        hint_levels=len(row.hint or {}),
        source_game_id=row.source_game_id,
        source_ply=row.source_ply,
    )


__all__ = ["router"]
