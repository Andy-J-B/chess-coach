"""Deterministic move selection for playing against Stockfish.

Post-game analysis uses the same engine pool and conventions (White-POV scores,
rank-1 PV); this module isolates the small amount of validation and evaluation
needed when a position comes from the API instead of the ingestion pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import cast

import chess

from app.core.errors import EngineUnavailable, ValidationFailed
from app.core.types import Classification, EngineLine, EvalScore
from app.core.winprob import classify, cp_loss, mate_to_cp, win_pct_from_score


@dataclass(frozen=True)
class PlayableLine:
    rank: int
    uci: str
    san: str
    score: EvalScore


@dataclass(frozen=True)
class MoveAssessment:
    uci: str
    san: str
    classification: Classification
    played_best: bool
    cp_loss: int
    win_loss: float
    best_uci: str
    best_san: str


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


def parse_playable_move(board: chess.Board, raw: str) -> chess.Move:
    """Parse a UCI or SAN move and ensure it is legal in this position."""

    text = raw.strip()
    try:
        move = chess.Move.from_uci(text.lower())
    except ValueError:
        try:
            move = board.parse_san(text)
        except ValueError as exc:
            raise ValidationFailed(f"Invalid move: {raw}") from exc
    if move not in board.legal_moves:
        raise ValidationFailed("Move is not legal in this position")
    return move


def build_playable_lines(
    board: chess.Board, lines: list[EngineLine], limit: int = 3
) -> list[PlayableLine]:
    """Convert ranked engine lines into legal moves with SAN and scores."""

    ranked = sorted(lines, key=lambda line: line.rank)
    best_move, best_score = choose_engine_move(board, lines)
    result = [
        PlayableLine(
            rank=1,
            uci=best_move.uci(),
            san=board.san(best_move),
            score=best_score,
        )
    ]
    for line in ranked:
        if len(result) >= limit:
            break
        if not line.pv_uci:
            continue
        try:
            move = chess.Move.from_uci(line.pv_uci[0])
        except ValueError:
            continue
        if move not in board.legal_moves or move == best_move:
            continue
        result.append(
            PlayableLine(
                rank=len(result) + 1,
                uci=move.uci(),
                san=board.san(move),
                score=line.score,
            )
        )
    return result


def best_evaluation(lines: list[EngineLine]) -> EvalScore:
    """Return the rank-1 White-POV score, or fail if the engine gave none."""

    ranked = sorted(lines, key=lambda line: line.rank)
    if not ranked:
        raise EngineUnavailable("Stockfish returned no evaluation for this position")
    return ranked[0].score


def terminal_evaluation(board: chess.Board, mover: chess.Color) -> EvalScore:
    """Score a finished position from the mover's delivery of the result."""

    if board.is_checkmate():
        mate = 1 if mover == chess.WHITE else -1
        return EvalScore(cp=mate_to_cp(mate), mate=mate)
    return EvalScore(cp=0, mate=None)


def assess_played_move(
    board: chess.Board,
    played: chess.Move,
    before_lines: list[EngineLine],
    after_score: EvalScore,
    *,
    excellent_max: float,
    good_max: float,
    inaccuracy_max: float,
    mistake_max: float,
) -> MoveAssessment:
    """Rate a played move against Stockfish's rank-1 line and eval loss."""

    best_move, best_score = choose_engine_move(board, before_lines)
    mover = board.turn
    played_best = played == best_move
    if played_best:
        win_loss = 0.0
        loss = 0
        classification: Classification = "best"
    else:
        win_before = win_pct_from_score(best_score, mover)
        win_after = win_pct_from_score(after_score, mover)
        win_loss = max(0.0, win_before - win_after)
        loss = cp_loss(best_score, after_score, mover)
        classification = cast(
            Classification,
            classify(
                win_loss,
                played_best,
                excellent_max=excellent_max,
                good_max=good_max,
                inaccuracy_max=inaccuracy_max,
                mistake_max=mistake_max,
            ),
        )
    return MoveAssessment(
        uci=played.uci(),
        san=board.san(played),
        classification=classification,
        played_best=played_best,
        cp_loss=loss,
        win_loss=win_loss,
        best_uci=best_move.uci(),
        best_san=board.san(best_move),
    )
