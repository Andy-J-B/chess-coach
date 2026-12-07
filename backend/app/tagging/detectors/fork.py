"""Fork detector: one piece attacks ≥2 valuable/undefended targets."""

from __future__ import annotations

import chess

from app.core.chess_utils import piece_value
from app.tagging.exchange import MotifHit, piece_name, replay, see

PIECE_TYPES = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.PAWN)


def detect(board_before: chess.Board, pv: list[chess.Move], mover: chess.Color) -> list[MotifHit]:
    if not pv:
        return []
    board, played = replay(board_before, pv)
    if not played:
        return []
    move = played[0]
    forker = board.piece_at(move.to_square)
    if forker is None or forker.color != mover:
        return []

    targets: list[tuple[int, chess.Piece]] = []
    for square in board.attacks(move.to_square):
        target = board.piece_at(square)
        if target is None or target.color == mover:
            continue
        defended = bool(board.attackers(target.color, square))
        if (
            target.piece_type == chess.KING
            or not defended
            or piece_value(target.piece_type) >= piece_value(forker.piece_type)
        ):
            targets.append((square, target))
    if len(targets) < 2:
        return []

    wins_material = board.is_check()
    if not wins_material:
        next_board = board
        for reply in played[1:]:
            if (
                next_board.turn == mover
                and next_board.is_capture(reply)
                and see(next_board, reply) >= 0
            ):
                wins_material = True
                break
            if reply not in next_board.legal_moves:
                break
            next_board.push(reply)
    if not wins_material and all(board.attackers(piece.color, sq) for sq, piece in targets):
        return []

    return [
        MotifHit(
            motif="fork",
            squares=[chess.square_name(move.to_square)]
            + [chess.square_name(sq) for sq, _ in targets],
            pieces=[piece_name(forker)] + [piece_name(p) for _, p in targets],
            details={
                "forker": chess.square_name(move.to_square),
                "targets": [chess.square_name(sq) for sq, _ in targets],
            },
        )
    ]
