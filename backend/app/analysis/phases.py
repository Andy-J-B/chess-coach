"""Game phase and endgame type classification (docs/02 §2.5)."""

from __future__ import annotations

import chess

from app.core.chess_utils import non_pawn_piece_count
from app.core.config import AnalysisConfig, settings


def phase_for(board: chess.Board, ply: int, config: AnalysisConfig | None = None) -> str:
    cfg = config or settings.analysis
    pieces = non_pawn_piece_count(board)
    queens = len(board.pieces(chess.QUEEN, chess.WHITE)) + len(
        board.pieces(chess.QUEEN, chess.BLACK)
    )
    if pieces <= cfg.endgame_piece_threshold or (
        queens == 0 and pieces <= cfg.endgame_no_queen_threshold
    ):
        return "endgame"
    if ply <= cfg.opening_max_ply and pieces >= cfg.opening_min_pieces:
        return "opening"
    return "middlegame"


def endgame_type(board: chess.Board) -> str | None:
    """Material signature used by weakness aggregation."""

    queens = len(board.pieces(chess.QUEEN, chess.WHITE)) + len(
        board.pieces(chess.QUEEN, chess.BLACK)
    )
    rooks = len(board.pieces(chess.ROOK, chess.WHITE)) + len(board.pieces(chess.ROOK, chess.BLACK))
    minors = (
        len(board.pieces(chess.BISHOP, chess.WHITE))
        + len(board.pieces(chess.BISHOP, chess.BLACK))
        + len(board.pieces(chess.KNIGHT, chess.WHITE))
        + len(board.pieces(chess.KNIGHT, chess.BLACK))
    )
    if queens:
        return "queen"
    if rooks and minors:
        return "rook_minor"
    if rooks:
        return "rook"
    if minors:
        return "minor_piece"
    if board.pieces(chess.PAWN, chess.WHITE) or board.pieces(chess.PAWN, chess.BLACK):
        return "pawn"
    return None
