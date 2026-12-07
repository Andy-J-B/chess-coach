"""Static exchange evaluation and detector primitives."""

from __future__ import annotations

from dataclasses import dataclass, field

import chess

from app.core.chess_utils import PIECE_VALUES, piece_value

PIECE_NAMES = {
    chess.PAWN: "pawn",
    chess.KNIGHT: "knight",
    chess.BISHOP: "bishop",
    chess.ROOK: "rook",
    chess.QUEEN: "queen",
    chess.KING: "king",
}


@dataclass
class MotifHit:
    motif: str
    squares: list[str] = field(default_factory=list)
    pieces: list[str] = field(default_factory=list)
    details: dict[str, object] = field(default_factory=dict)


def piece_name(piece: chess.Piece | None) -> str:
    if piece is None:
        return "piece"
    return PIECE_NAMES.get(piece.piece_type, "piece")


def replay(board: chess.Board, pv: list[chess.Move]) -> tuple[chess.Board, list[chess.Move]]:
    copy = board.copy()
    played: list[chess.Move] = []
    for move in pv:
        if move not in copy.legal_moves:
            break
        copy.push(move)
        played.append(move)
    return copy, played


def see(board: chess.Board, move: chess.Move) -> int:
    """Static exchange evaluation in pawn units for a capture."""

    if not board.is_capture(move):
        return 0
    captured = board.piece_at(move.to_square)
    gain = PIECE_VALUES.get(captured.piece_type, 1) if captured else 1
    if move.promotion:
        gain += PIECE_VALUES.get(move.promotion, 0) - PIECE_VALUES[chess.PAWN]
    copy = board.copy()
    if move not in copy.legal_moves:
        return 0
    copy.push(move)
    return gain - _see_recapture(copy, move.to_square, copy.turn)


def _see_recapture(board: chess.Board, square: int, side: chess.Color) -> int:
    target = board.piece_at(square)
    if target is None:
        return 0
    attackers = sorted(board.attackers(side, square), key=lambda sq: _attacker_value(board, sq))
    for attacker_sq in attackers:
        attacker = board.piece_at(attacker_sq)
        if attacker is None:
            continue
        move = chess.Move(attacker_sq, square)
        if move not in board.legal_moves:
            continue
        captured_value = PIECE_VALUES.get(target.piece_type, 0)
        copy = board.copy()
        copy.push(move)
        return captured_value - _see_recapture(copy, square, copy.turn)
    return 0


def _attacker_value(board: chess.Board, square: int) -> int:
    piece = board.piece_at(square)
    return piece_value(piece.piece_type) if piece else 0


def between_squares(a: int, b: int) -> set[int]:
    return set(chess.SquareSet(chess.between(a, b)))


def collinear(a: int, b: int, c: int) -> bool:
    """True if c lies on the line between a and b (endpoints included)."""

    return c in between_squares(a, b) | {a, b}
