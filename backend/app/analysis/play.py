"""Deterministic move selection for playing against Stockfish.

Post-game analysis uses the same engine pool and conventions (White-POV scores,
rank-1 PV); this module isolates the small amount of validation needed when a
position comes from the API instead of the ingestion pipeline.
"""

from __future__ import annotations

import chess

from app.core.errors import EngineUnavailable, ValidationFailed
from app.core.types import EngineLine, EvalScore


def parse_playable_board(fen: str) -> chess.Board:
    """Parse a FEN and reject positions where no move can be played."""

    try:
        board = chess.Board(fen)
    except ValueError as exc:
        raise ValidationFailed(f"Invalid FEN: {exc}") from exc
    if board.is_game_over():
        raise ValidationFailed("Position is already over")
    return board


def choose_engine_move(board: chess.Board, lines: list[EngineLine]) -> tuple[chess.Move, EvalScore]:
    """Return the rank-1 legal move and its White-POV score."""

    ranked = sorted(lines, key=lambda line: line.rank)
    if not ranked or not ranked[0].pv_uci:
        raise EngineUnavailable("Stockfish returned no move for this position")
    best = ranked[0]
    try:
        move = chess.Move.from_uci(best.pv_uci[0])
    except ValueError as exc:
        raise EngineUnavailable("Stockfish returned an invalid move") from exc
    if move not in board.legal_moves:
        raise EngineUnavailable("Stockfish returned an illegal move")
    return move, best.score
