"""Endgame classification used by weakness aggregation (docs/03 §7)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis.phases import endgame_type
from app.core.chess_utils import board_from_fen


def endgame_type_at_first_endgame(session: Session, game_id: int) -> str | None:
    """Material signature at the first endgame-phase position of a game."""

    from app.db.models import Move

    move = session.scalar(
        select(Move)
        .where(Move.game_id == game_id, Move.phase == "endgame")
        .order_by(Move.ply)
        .limit(1)
    )
    if move is None:
        return None
    return endgame_type(board_from_fen(move.fen_before))
