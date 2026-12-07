"""Skewer detector: a valuable piece is forced to move, exposing one behind."""

from __future__ import annotations

import chess

from app.core.chess_utils import piece_value
from app.tagging.detectors.pin import DIRECTIONS, SLIDERS, _first_piece, _slider_reaches
from app.tagging.exchange import MotifHit, piece_name, replay


def detect(board_before: chess.Board, pv: list[chess.Move], mover: chess.Color) -> list[MotifHit]:
    if not pv:
        return []
    board, played = replay(board_before, pv)
    if not played:
        return []
    hits: list[MotifHit] = []
    for slider_sq, slider in board.piece_map().items():
        if slider.color != mover or slider.piece_type not in SLIDERS:
            continue
        for df, dr in DIRECTIONS:
            front = _first_piece(board, slider_sq, df, dr)
            if front is None:
                continue
            front_sq, front_piece = front
            if front_piece.color == mover:
                continue
            behind = _first_piece(board, front_sq, df, dr)
            if behind is None:
                continue
            behind_sq, behind_piece = behind
            if behind_piece.color == mover:
                continue
            if not _slider_reaches(slider.piece_type, slider_sq, front_sq):
                continue
            front_is_king = front_piece.piece_type == chess.KING
            behind_is_king = behind_piece.piece_type == chess.KING
            if behind_is_king:
                continue  # front piece in front of a king is a pin, not a skewer
            if front_is_king or piece_value(front_piece.piece_type) > piece_value(
                behind_piece.piece_type
            ):
                hits.append(
                    MotifHit(
                        motif="skewer",
                        squares=[
                            chess.square_name(slider_sq),
                            chess.square_name(front_sq),
                            chess.square_name(behind_sq),
                        ],
                        pieces=[
                            piece_name(slider),
                            piece_name(front_piece),
                            piece_name(behind_piece),
                        ],
                        details={
                            "slider": chess.square_name(slider_sq),
                            "front": chess.square_name(front_sq),
                            "behind": chess.square_name(behind_sq),
                        },
                    )
                )
    return _dedupe(hits)


def _dedupe(hits: list[MotifHit]) -> list[MotifHit]:
    seen: set[tuple[str, ...]] = set()
    out = []
    for hit in hits:
        key = (hit.motif, *hit.squares)
        if key not in seen:
            seen.add(key)
            out.append(hit)
    return out
