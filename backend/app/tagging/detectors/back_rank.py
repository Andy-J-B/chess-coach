"""Back-rank mate detector."""

from __future__ import annotations

import chess

from app.tagging.exchange import MotifHit, replay


def detect(board_before: chess.Board, pv: list[chess.Move], mover: chess.Color) -> list[MotifHit]:
    board, played = replay(board_before, pv)
    if not played or not board.is_checkmate():
        return []
    mated = not mover
    king_sq = board.king(mated)
    if king_sq is None:
        return []
    rank = chess.square_rank(king_sq)
    if rank not in (0, 7):
        return []
    # Own pawns on the rank in front of the king are what create the back rank.
    front_rank = 1 if rank == 0 else 6
    file = chess.square_file(king_sq)
    pawn_shield = False
    for df in (-1, 0, 1):
        f = file + df
        if 0 <= f < 8:
            piece = board.piece_at(chess.square(f, front_rank))
            if piece is not None and piece.color == mated and piece.piece_type == chess.PAWN:
                pawn_shield = True
                break
    if not pawn_shield:
        return []
    return [
        MotifHit(
            motif="back_rank",
            squares=[chess.square_name(king_sq)],
            pieces=["king", "pawn"],
            details={
                "mated_king": chess.square_name(king_sq),
                "mate_in": max(1, (len(played) + 1) // 2),
            },
        )
    ]
