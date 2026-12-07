"""Trapped piece detector: an attacked piece has no safe square."""

from __future__ import annotations

from typing import cast

import chess

from app.core.chess_utils import piece_value
from app.tagging.exchange import MotifHit, piece_name, see


def _has_safe_square(board: chess.Board, square: int, piece: chess.Piece) -> bool:
    """Approximate mobility check for a piece that is not currently to move."""

    for destination in board.attacks(square):
        occupant = board.piece_at(destination)
        if occupant is not None and occupant.color == piece.color:
            continue
        if occupant is not None:
            if occupant.piece_type == chess.KING:
                # A piece can never move onto the enemy king.
                continue
            defenders = board.attackers(occupant.color, destination)
            if not defenders or piece_value(occupant.piece_type) >= piece_value(piece.piece_type):
                return True
            continue
        if not board.is_attacked_by(not piece.color, destination):
            return True
    return False


def _capture_ply(
    board_before: chess.Board, pv: list[chess.Move], mover: chess.Color, square: int
) -> int | None:
    board = board_before.copy()
    for index, move in enumerate(pv[:8]):
        if move not in board.legal_moves:
            break
        if board.turn == mover and move.to_square == square and board.is_capture(move):
            return index
        board.push(move)
    return None


def detect(board_before: chess.Board, pv: list[chess.Move], mover: chess.Color) -> list[MotifHit]:
    if not pv:
        return []
    hits: list[MotifHit] = []
    for square, piece in board_before.piece_map().items():
        if piece.color == mover or piece.piece_type in (chess.KING, chess.PAWN):
            continue
        if not board_before.is_attacked_by(mover, square):
            continue
        if _has_safe_square(board_before, square, piece):
            continue
        ply = _capture_ply(board_before, pv, mover, square)
        if ply is None:
            continue
        board = board_before.copy()
        for move in pv[:ply]:
            if move not in board.legal_moves:
                break
            board.push(move)
        capture = next(
            (m for m in board.legal_moves if m.to_square == square and board.is_capture(m)),
            None,
        )
        if capture is None or see(board, capture) < 0:
            continue
        hits.append(
            MotifHit(
                motif="trapped_piece",
                squares=[chess.square_name(square)],
                pieces=[piece_name(piece)],
                details={
                    "trapped": chess.square_name(square),
                    "value": piece_value(piece.piece_type),
                    "ply_offset": ply,
                },
            )
        )
    hits.sort(key=lambda hit: -cast(int, hit.details.get("value", 0)))
    return hits[:2]
