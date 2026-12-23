"""Opening theory trainer: curated book lookup and deterministic move grading."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.schemas import (
    OpeningHintRequest,
    OpeningHintResponse,
    OpeningList,
    OpeningMove,
    OpeningMoveRequest,
    OpeningMoveResponse,
    OpeningStartRequest,
    OpeningState,
    OpeningSummary,
)
from app.core.errors import NotFound, ValidationFailed
from app.openings import book

router = APIRouter(tags=["openings"])


def _move_out(move: book.BookMove) -> OpeningMove:
    return OpeningMove(uci=move.uci, san=move.san)


def _state_out(state: book.OpeningState) -> OpeningState:
    return OpeningState(
        opening_id=state.opening_id,
        opening_name=state.opening_name,
        line_name=state.line_name,
        player_color=state.player_color,
        fen=state.fen,
        side_to_move=state.side_to_move,
        history_uci=list(state.history_uci),
        history_san=list(state.history_san),
        last_move=_move_out(state.last_move) if state.last_move is not None else None,
        status=state.status,
    )


def _not_found(exc: book.OpeningNotFound) -> NotFound:
    return NotFound(str(exc))


@router.get("/openings", response_model=OpeningList)
def list_openings() -> OpeningList:
    return OpeningList(
        items=[
            OpeningSummary(
                id=item.id,
                eco=item.eco,
                name=item.name,
                summary=item.summary,
                line_count=item.line_count,
                variations=list(item.variations),
            )
            for item in book.list_openings()
        ]
    )


@router.post("/openings/{opening_id}/start", response_model=OpeningState)
def start_opening(opening_id: str, body: OpeningStartRequest) -> OpeningState:
    try:
        state = book.start(
            opening_id,
            body.player_color,
            avoid_uci=body.avoid_uci,
        )
    except book.OpeningNotFound as exc:
        raise _not_found(exc) from exc
    return _state_out(state)


@router.post("/openings/{opening_id}/moves", response_model=OpeningMoveResponse)
def play_opening_move(opening_id: str, body: OpeningMoveRequest) -> OpeningMoveResponse:
    try:
        outcome = book.play_move(
            opening_id,
            body.player_color,
            body.history_uci,
            body.move_uci,
            avoid_uci=body.avoid_uci,
        )
    except book.OpeningNotFound as exc:
        raise _not_found(exc) from exc
    except (book.InvalidOpeningHistory, book.IllegalOpeningMove) as exc:
        raise ValidationFailed(str(exc)) from exc
    return OpeningMoveResponse(
        accepted=outcome.accepted,
        feedback=outcome.feedback,
        state=_state_out(outcome.state),
        attempted_move=(
            _move_out(outcome.attempted_move) if outcome.attempted_move is not None else None
        ),
    )


@router.post("/openings/{opening_id}/hint", response_model=OpeningHintResponse)
def opening_hint(opening_id: str, body: OpeningHintRequest) -> OpeningHintResponse:
    try:
        moves = book.allowed_moves(opening_id, body.player_color, body.history_uci)
    except book.OpeningNotFound as exc:
        raise _not_found(exc) from exc
    except book.InvalidOpeningHistory as exc:
        raise ValidationFailed(str(exc)) from exc
    return OpeningHintResponse(moves=[_move_out(move) for move in moves])


__all__ = ["router"]
