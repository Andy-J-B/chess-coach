"""Hanging piece detector: an enemy piece is loose and the PV takes it."""

from __future__ import annotations

from typing import cast

import chess

from app.core.chess_utils import piece_value
from app.tagging.exchange import MotifHit, piece_name, see

PIECE_NAMES = {
    chess.PAWN: "pawn",
    chess.KNIGHT: "knight",
    chess.BISHOP: "bishop",
    chess.ROOK: "rook",
    chess.QUEEN: "queen",
}


def _capture_ply(
    board_before: chess.Board, pv: list[chess.Move], mover: chess.Color, square: int
) -> int | None:
    """Index in `pv` where `mover` captures on `square`, if any."""

    board = board_before.copy()
    for index, move in enumerate(pv[:8]):
        if move not in board.legal_moves:
            break
        if board.turn == mover and move.to_square == square and board.is_capture(move):
            return index
        board.push(move)
    return None


def detect(board_before: chess.Board, pv: list[chess.Move], mover: chess.Color) -> list[MotifHit]:
    """A piece is hanging when the mover can win it and the engine line does.

    "Hanging" means undefended, or attacked by a cheaper piece than the victim.
    We inspect `board_before` (the position where the PV starts) so the motif
    is about the target, not merely about the capture itself.
    """

    if not pv:
        return []
    hits: list[MotifHit] = []
    for square, victim in board_before.piece_map().items():
        if victim.color == mover or victim.piece_type == chess.KING:
            continue
        attackers = board_before.attackers(mover, square)
        if not attackers:
            continue
        defenders = board_before.attackers(victim.color, square)
        cheapest_attacker = min(
            (board_before.piece_at(sq) for sq in attackers),
            key=lambda piece: piece_value(piece.piece_type) if piece else 99,
        )
        assert cheapest_attacker is not None
        loose = not defenders
        favourable = piece_value(cheapest_attacker.piece_type) < piece_value(victim.piece_type)
        if not loose and not favourable:
            continue
        ply = _capture_ply(board_before, pv, mover, square)
        if ply is None:
            continue
        # SEE must be positive for the actual capture in the line (cheap sanity).
        board = board_before.copy()
        for move in pv[:ply]:
            if move not in board.legal_moves:
                break
            board.push(move)
        capture = next(
            (m for m in board.legal_moves if m.to_square == square and board.is_capture(m)),
            None,
        )
        if capture is None or see(board, capture) <= 0:
            continue
        hits.append(
            MotifHit(
                motif="hanging_piece",
                squares=[chess.square_name(square)],
                pieces=[PIECE_NAMES.get(victim.piece_type, "piece")],
                details={
                    "hanging": chess.square_name(square),
                    "attacker": chess.square_name(next(iter(attackers))),
                    "value": piece_value(victim.piece_type),
                    "undefended": loose,
                    "ply_offset": ply,
                },
            )
        )
    hits.sort(key=lambda hit: -cast(int, hit.details.get("value", 0)))
    return hits[:2]


def detect_capture(
    board_before: chess.Board, pv: list[chess.Move], mover: chess.Color
) -> list[MotifHit]:
    """A capture in the PV wins material by SEE (includes the played move)."""

    if not pv:
        return []
    board = board_before.copy()
    for index, move in enumerate(pv[:4]):
        if move not in board.legal_moves:
            break
        if board.turn == mover and board.is_capture(move):
            gain = see(board, move)
            if gain >= 2:
                captured = board.piece_at(move.to_square)
                return [
                    MotifHit(
                        motif="capture_free_material",
                        squares=[
                            chess.square_name(move.from_square),
                            chess.square_name(move.to_square),
                        ],
                        pieces=[piece_name(captured)],
                        details={
                            "see": gain,
                            "captured": piece_name(captured),
                            "ply_offset": index,
                        },
                    )
                ]
        board.push(move)
    return []
