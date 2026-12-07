"""Pin detector: enemy piece on a line in front of a more valuable target."""

from __future__ import annotations

import chess

from app.core.chess_utils import piece_value
from app.tagging.exchange import MotifHit, piece_name, replay

SLIDERS = (chess.BISHOP, chess.ROOK, chess.QUEEN)
DIRECTIONS = (
    (1, 0),
    (-1, 0),
    (0, 1),
    (0, -1),
    (1, 1),
    (1, -1),
    (-1, 1),
    (-1, -1),
)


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
        for file_step, rank_step in DIRECTIONS:
            pinned = _first_piece(board, slider_sq, file_step, rank_step)
            if pinned is None:
                continue
            pinned_sq, pinned_piece = pinned
            if pinned_piece.color == mover:
                continue
            behind = _first_piece_after(board, pinned_sq, file_step, rank_step)
            if behind is None:
                continue
            target_sq, target = behind
            if target.color == mover:
                continue
            if target.piece_type == chess.KING or piece_value(target.piece_type) > piece_value(
                pinned_piece.piece_type
            ):
                # Only count if the pin is geometrically valid for this slider type.
                if not _slider_reaches(slider.piece_type, slider_sq, pinned_sq):
                    continue
                hits.append(
                    MotifHit(
                        motif="pin",
                        squares=[
                            chess.square_name(slider_sq),
                            chess.square_name(pinned_sq),
                            chess.square_name(target_sq),
                        ],
                        pieces=[piece_name(slider), piece_name(pinned_piece), piece_name(target)],
                        details={
                            "slider": chess.square_name(slider_sq),
                            "pinned": chess.square_name(pinned_sq),
                            "target": chess.square_name(target_sq),
                        },
                    )
                )
    return _dedupe(hits)


def _slider_reaches(slider_type: int, start: int, end: int) -> bool:
    start_file, start_rank = chess.square_file(start), chess.square_rank(start)
    end_file, end_rank = chess.square_file(end), chess.square_rank(end)
    if slider_type == chess.ROOK:
        return start_file == end_file or start_rank == end_rank
    if slider_type == chess.BISHOP:
        return abs(start_file - end_file) == abs(start_rank - end_rank)
    return True


def _first_piece(
    board: chess.Board, square: int, df: int, dr: int
) -> tuple[int, chess.Piece] | None:
    file, rank = chess.square_file(square), chess.square_rank(square)
    while True:
        file += df
        rank += dr
        if not (0 <= file < 8 and 0 <= rank < 8):
            return None
        sq = chess.square(file, rank)
        piece = board.piece_at(sq)
        if piece is not None:
            return sq, piece


def _first_piece_after(
    board: chess.Board, square: int, df: int, dr: int
) -> tuple[int, chess.Piece] | None:
    return _first_piece(board, square, df, dr)


def _dedupe(hits: list[MotifHit]) -> list[MotifHit]:
    seen: set[tuple[str, ...]] = set()
    out: list[MotifHit] = []
    for hit in hits:
        key = (hit.motif, *hit.squares)
        if key not in seen:
            seen.add(key)
            out.append(hit)
    return out
