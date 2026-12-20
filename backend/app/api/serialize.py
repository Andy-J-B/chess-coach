"""ORM → API schema conversion helpers."""

from __future__ import annotations

from typing import cast

import chess

from app.api.schemas import GameDetail, GameSummary, MoveOut, TagOut
from app.core.types import Classification, EvalScore
from app.db.models import Game, Move


def _best_san(move: Move) -> str | None:
    if not move.best_uci:
        return None
    try:
        board = chess.Board(move.fen_before)
        candidate = chess.Move.from_uci(move.best_uci)
    except ValueError:
        return None
    if candidate not in board.legal_moves:
        return None
    return board.san(candidate)


def _eval_after(move: Move) -> EvalScore | None:
    if move.eval_after_cp is None and move.eval_after_mate is None:
        return None
    return EvalScore(cp=move.eval_after_cp or 0, mate=move.eval_after_mate)


def game_summary(game: Game) -> GameSummary:
    white = game.user_color == "white"
    stats = game.stats
    accuracy_user = None
    accuracy_opponent = None
    acpl_user = None
    acpl_opponent = None
    blunders_user = None
    mistakes_user = None
    inaccuracies_user = None
    if stats is not None:
        if white:
            accuracy_user = stats.accuracy_white
            accuracy_opponent = stats.accuracy_black
            acpl_user = stats.acpl_white
            acpl_opponent = stats.acpl_black
        else:
            accuracy_user = stats.accuracy_black
            accuracy_opponent = stats.accuracy_white
            acpl_user = stats.acpl_black
            acpl_opponent = stats.acpl_white
        blunders_user = stats.blunders_user
        mistakes_user = stats.mistakes_user
        inaccuracies_user = stats.inaccuracies_user
    return GameSummary(
        id=game.id,
        url=game.url,
        end_time=game.end_time,
        time_class=game.time_class,
        time_control=game.time_control,
        user_color=game.user_color,
        opponent=game.black_username if white else game.white_username,
        user_rating=game.white_rating if white else game.black_rating,
        opponent_rating=game.black_rating if white else game.white_rating,
        result=game.user_result,
        accuracy_user=accuracy_user,
        accuracy_opponent=accuracy_opponent,
        acpl_user=acpl_user,
        acpl_opponent=acpl_opponent,
        blunders_user=blunders_user,
        mistakes_user=mistakes_user,
        inaccuracies_user=inaccuracies_user,
        opening_name=game.opening_name,
        analysis_depth=game.analysis_depth,
    )


def move_out(move: Move) -> MoveOut:
    return MoveOut(
        id=move.id,
        ply=move.ply,
        color=move.color,
        san=move.san,
        uci=move.uci,
        fen_before=move.fen_before,
        fen_after=move.fen_after,
        eval=_eval_after(move),
        win_before=move.win_before,
        win_after=move.win_after,
        win_loss=move.win_loss,
        accuracy=move.accuracy,
        classification=cast(Classification | None, move.classification),
        phase=move.phase,
        clock_ms_after=move.clock_ms_after,
        time_spent_ms=move.time_spent_ms,
        is_user_move=move.is_user_move,
        best_uci=move.best_uci,
        best_san=_best_san(move),
        tags=[
            TagOut(tag=tag.tag, role=tag.role, details=dict(tag.details or {})) for tag in move.tags
        ],
    )


def game_detail(game: Game) -> GameDetail:
    summary = game_summary(game)
    return GameDetail(
        **summary.model_dump(),
        pgn=game.pgn,
        moves=[move_out(move) for move in game.moves],
    )
