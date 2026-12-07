"""Forced mate detector."""

from __future__ import annotations

import chess

from app.tagging.exchange import MotifHit, replay


def detect(board_before: chess.Board, pv: list[chess.Move], mover: chess.Color) -> list[MotifHit]:
    board, played = replay(board_before, pv)
    if not played or not board.is_checkmate():
        return []
    mate_in = max(1, (len(played) + 1) // 2)
    mated_king = board.king(not mover)
    return [
        MotifHit(
            motif="mate_in_n",
            squares=[chess.square_name(mated_king)] if mated_king is not None else [],
            pieces=["king"],
            details={"mate_in": mate_in, "plies": len(played)},
        )
    ]
