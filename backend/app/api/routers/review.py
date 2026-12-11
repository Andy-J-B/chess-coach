"""Mistake review: reopen real positions the user can learn from (docs/08)."""

from __future__ import annotations

from typing import Literal, cast

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_user
from app.api.schemas import MistakesResponse
from app.core.chess_utils import uci_to_san
from app.core.types import Classification, MistakeExample
from app.db.models import Game, Move, MoveTag, Scenario
from app.db.session import get_session
from app.scenarios.focus import Focus, focus_from_key, focus_tag_names, matches_move
from app.tagging.detectors import DETECTORS

router = APIRouter(tags=["review"])

# Weakness profiles keep the ten worst examples. Scanning more than this is
# unnecessary for a review page and would make the query grow with history.
MAX_SCAN = 1000
CLASSIFICATIONS = ("inaccuracy", "mistake", "blunder")
ISSUE_ROLES = ("mistake_cause", "missed_opportunity")
ISSUE_TAGS = {
    "time_trouble",
    "opening_deviation",
    "lost_won_position",
    "failed_conversion",
    "failed_to_hold",
    "missed_tactic",
    "allowed_tactic",
}


@router.get("/users/{username}/mistakes", response_model=MistakesResponse)
def list_mistakes(
    response: Response,
    username: str,
    scope: str = "all",
    weakness: str | None = None,
    sort: Literal["worst", "recent"] = "worst",
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_session),
) -> MistakesResponse:
    """List analysed user mistakes, optionally narrowed to one weakness key.

    The ordering and every field come from stored engine output and detector
    tags. This endpoint never evaluates a position; it only makes existing
    deterministic facts navigable.
    """

    user = require_user(session, username)
    focus = focus_from_key(weakness) if weakness else None
    moves = _load_moves(session, user.id, scope, focus)
    if focus is not None:
        moves = [move for move in moves if matches_move(move, focus)]
    moves.sort(key=_worst_order if sort == "worst" else _recent_order)

    scenario_by_source = _scenario_sources(session, user.id)
    items = [
        _example(move, focus, scenario_by_source.get((move.game_id, move.ply)))
        for move in moves[:limit]
    ]
    response.headers["Cache-Control"] = "private, max-age=30"
    return MistakesResponse(scope=scope, sort=sort, total=len(moves), items=items)


def _load_moves(session: Session, user_id: int, scope: str, focus: Focus | None) -> list[Move]:
    stmt = (
        select(Move)
        .join(Game, Move.game_id == Game.id)
        .where(Game.user_id == user_id, Move.is_user_move.is_(True))
        .options(
            selectinload(Move.tags),
            selectinload(Move.game).selectinload(Game.stats),
        )
        .order_by(Move.win_loss.desc().nulls_last(), Move.id.desc())
        .limit(MAX_SCAN)
    )
    if scope != "all":
        stmt = stmt.where(Game.time_class == scope)
    if focus is not None:
        names = focus_tag_names(focus)
        if not names:
            return []
        stmt = stmt.where(Move.tags.any(MoveTag.tag.in_(sorted(names))))
    else:
        stmt = stmt.where(
            or_(
                Move.classification.in_(CLASSIFICATIONS),
                Move.tags.any(MoveTag.role.in_(ISSUE_ROLES)),
                Move.tags.any(MoveTag.tag.in_(sorted(ISSUE_TAGS))),
            )
        )
    return list(session.scalars(stmt))


def _scenario_sources(session: Session, user_id: int) -> dict[tuple[int, int], int]:
    rows = session.execute(
        select(Scenario.id, Scenario.source_game_id, Scenario.source_ply).where(
            Scenario.user_id == user_id,
            Scenario.source_game_id.is_not(None),
            Scenario.source_ply.is_not(None),
        )
    )
    return {
        (int(game_id), int(ply)): int(scenario_id)
        for scenario_id, game_id, ply in rows
        if game_id is not None and ply is not None
    }


def _example(move: Move, focus: Focus | None, scenario_id: int | None) -> MistakeExample:
    game = move.game
    white = game.user_color == "white"
    opponent = game.black_username if white else game.white_username
    return MistakeExample(
        move_id=move.id,
        game_id=move.game_id,
        ply=move.ply,
        san=move.san,
        best_san=_best_san(move),
        classification=cast(Classification | None, move.classification),
        win_loss=move.win_loss,
        phase=move.phase,
        tags=[tag.tag for tag in move.tags],
        weakness_key=focus.key if focus is not None else _weakness_key(move),
        opening_name=game.opening_name,
        time_class=game.time_class,
        end_time=game.end_time,
        opponent=opponent,
        result=game.user_result,
        game_url=game.url,
        scenario_id=scenario_id,
    )


def _best_san(move: Move) -> str | None:
    if not move.best_uci:
        return None
    try:
        return uci_to_san(move.fen_before, move.best_uci)
    except ValueError:
        return None


def _weakness_key(move: Move) -> str | None:
    """Pick the weakness key that best describes this move for drill filtering."""

    tags = move.tags
    motif = next(
        (
            tag.tag
            for tag in tags
            if tag.tag in DETECTORS and tag.role in {"missed_opportunity", "mistake_cause"}
        ),
        None,
    )
    if motif is not None:
        role = next(tag.role for tag in tags if tag.tag == motif)
        return f"tag:{'missed_' if role == 'missed_opportunity' else 'allowed_'}{motif}"

    for tag in tags:
        if tag.tag == "opening_deviation":
            game = move.game
            raw = tag.details.get("eco") or (game.eco if game is not None else "") or ""
            eco = str(raw).upper()
            color = game.user_color if game is not None else ""
            return f"opening:{eco}:{color}" if eco else None
        if tag.tag in {"failed_conversion", "failed_to_hold"}:
            stats = move.game.stats if move.game is not None else None
            if stats is not None and stats.endgame_type:
                return f"endgame:{stats.endgame_type}"
        if tag.tag == "time_trouble":
            return "time:trouble"
        if tag.tag == "lost_won_position":
            return "conversion:lost_won"
        if tag.tag in {"hung_piece", "missed_tactic", "allowed_tactic"}:
            return f"tag:{tag.tag}"
    return None


def _worst_order(move: Move) -> tuple[float, float, int]:
    return (-(move.win_loss or 0.0), -_timestamp(move), -move.id)


def _recent_order(move: Move) -> tuple[float, float, int]:
    return (-_timestamp(move), -(move.win_loss or 0.0), -move.id)


def _timestamp(move: Move) -> float:
    game = move.game
    if game is None or game.end_time is None:
        return 0.0
    return game.end_time.timestamp()


__all__ = ["router"]
