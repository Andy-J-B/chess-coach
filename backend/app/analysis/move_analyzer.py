"""Per-move analysis: eval before/after, win% loss, accuracy, classification."""

from __future__ import annotations

import logging
from collections.abc import Callable

import chess
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis.engine_pool import EnginePool
from app.analysis.eval_cache import EvalCache
from app.analysis.game_stats import compute_game_stats
from app.analysis.phases import phase_for
from app.core.chess_utils import board_from_fen, fen_key
from app.core.config import AnalysisConfig, settings
from app.core.timing import incr, timed
from app.core.types import EngineLine, EvalScore
from app.core.winprob import (
    classify,
    mate_to_cp,
    move_accuracy,
    to_mover_pov,
    win_pct_from_score,
)
from app.db.models import Game, Move

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[int, int], None]


def run(
    session: Session,
    user_id: int,
    game_ids: list[int],
    depth: int | None = None,
    progress_cb: ProgressCallback | None = None,
    *,
    engine: EnginePool | None = None,
) -> None:
    """Analyse all positions of the given games, persist per-move metrics."""

    if not game_ids:
        return
    cfg = settings.analysis
    depth = depth or cfg.depth
    own_engine = engine is None
    pool = engine or EnginePool(cfg)
    try:
        with timed("analysis.load_games"):
            games = list(
                session.scalars(
                    select(Game)
                    .where(Game.id.in_(game_ids), Game.user_id == user_id)
                    .order_by(Game.end_time)
                )
            )
        if not games:
            return
        total = len(games)
        incr("analysis.games_total", total)
        with timed("analysis.engine_version"):
            engine_version = pool.version
        cache = EvalCache(
            session,
            pool,
            depth=depth,
            multipv=cfg.multipv,
            engine_version=engine_version,
            config=cfg,
            label="analysis",
        )
        for index, game in enumerate(games, start=1):
            with timed("analysis.game"):
                _analyse_game(session, game, cache, depth, cfg)
            if progress_cb is not None:
                progress_cb(index, total)
    finally:
        if own_engine:
            with timed("analysis.engine_close"):
                pool.close()


def _analyse_game(
    session: Session, game: Game, cache: EvalCache, depth: int, cfg: AnalysisConfig
) -> None:
    incr("analysis.games")
    with timed("analysis.load_moves"):
        moves = list(
            session.scalars(select(Move).where(Move.game_id == game.id).order_by(Move.ply))
        )
    if not moves:
        incr("analysis.empty_games")
        return
    fens = [move.fen_before for move in moves]
    fens.append(moves[-1].fen_after)
    incr("analysis.moves", len(moves))
    incr("analysis.positions", len(fens))
    with timed("analysis.eval_cache"):
        evaluations = cache.get_or_compute(fens, depth)

    with timed("analysis.apply_moves"):
        for move in moves:
            before_lines = _ranked(evaluations.get(fen_key(move.fen_before)))
            after_lines = _ranked(evaluations.get(fen_key(move.fen_after)))
            best = before_lines[0]
            best_uci = best.pv_uci[0] if best.pv_uci else None
            mover = chess.WHITE if move.color == "white" else chess.BLACK

            eval_before = best.score
            if best_uci is not None and best_uci == move.uci:
                eval_after = eval_before
            else:
                eval_after = after_lines[0].score

            win_before = win_pct_from_score(eval_before, mover)
            win_after = win_pct_from_score(eval_after, mover)
            win_loss = max(0.0, win_before - win_after)
            played_best = best_uci == move.uci

            move.eval_before_cp = eval_before.cp
            move.eval_before_mate = eval_before.mate
            move.eval_after_cp = eval_after.cp
            move.eval_after_mate = eval_after.mate
            move.best_uci = best_uci
            move.best_pv_uci = best.pv_uci[:8]
            move.second_best_cp = _cp(before_lines[1].score) if len(before_lines) > 1 else None
            move.win_before = win_before
            move.win_after = win_after
            move.win_loss = win_loss
            move.accuracy = move_accuracy(win_before, win_after)
            move.classification = classify(
                win_loss,
                played_best,
                excellent_max=cfg.excellent_max,
                good_max=cfg.good_max,
                inaccuracy_max=cfg.inaccuracy_max,
                mistake_max=cfg.mistake_max,
            )
            board = board_from_fen(move.fen_before)
            move.phase = phase_for(board, move.ply, cfg)

    game.analysis_depth = depth
    game.ingest_status = "analyzed"
    with timed("db.flush"):
        session.flush()
    with timed("analysis.game_stats"):
        compute_game_stats(session, game)


def _ranked(lines: list[EngineLine] | None) -> list[EngineLine]:
    if not lines:
        return [EngineLine(rank=1, score=EvalScore(cp=0), pv_uci=[])]
    return sorted(lines, key=lambda line: line.rank)


def _cp(score: EvalScore) -> int:
    return mate_to_cp(score.mate) if score.mate is not None else score.cp


def to_mover(score: EvalScore, color: str) -> EvalScore:
    return to_mover_pov(score, chess.WHITE if color == "white" else chess.BLACK)
