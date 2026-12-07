"""Discovered attack / double check detector."""

from __future__ import annotations

import chess

from app.core.chess_utils import piece_value
from app.tagging.exchange import MotifHit, collinear, piece_name, replay

SLIDERS = (chess.BISHOP, chess.ROOK, chess.QUEEN)


def detect(board_before: chess.Board, pv: list[chess.Move], mover: chess.Color) -> list[MotifHit]:
    if not pv:
        return []
    board, played = replay(board_before, pv)
    if not played:
        return []
    move = played[0]
    opponent = not mover
    hits: list[MotifHit] = []

    if board.is_check() and board.turn == opponent:
        king_sq = board.king(opponent)
        if king_sq is not None and len(board.attackers(mover, king_sq)) >= 2:
            hits.append(
                MotifHit(
                    motif="double_check",
                    squares=[chess.square_name(king_sq)],
                    pieces=["king"],
                    details={"attackers": len(board.attackers(mover, king_sq))},
                )
            )

    for slider_sq, slider in board.piece_map().items():
        if slider.color != mover or slider.piece_type not in SLIDERS or slider_sq == move.to_square:
            continue
        for target_sq in board.attacks(slider_sq):
            target = board.piece_at(target_sq)
            if target is None or target.color == mover:
                continue
            if target_sq in board_before.attacks(slider_sq):
                continue
            if not collinear(slider_sq, target_sq, move.from_square):
                continue
            hits.append(
                MotifHit(
                    motif="discovered_attack",
                    squares=[
                        chess.square_name(slider_sq),
                        chess.square_name(move.from_square),
                        chess.square_name(target_sq),
                    ],
                    pieces=[piece_name(slider), piece_name(target)],
                    details={
                        "slider": chess.square_name(slider_sq),
                        "unblocked_by": chess.square_name(move.from_square),
                        "target": chess.square_name(target_sq),
                        "target_value": piece_value(target.piece_type),
                    },
                )
            )
            break
    return hits
