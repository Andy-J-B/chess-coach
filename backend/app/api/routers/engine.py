"""Play against Stockfish from any analysed position."""

from __future__ import annotations

import threading

import chess
from fastapi import APIRouter

from app.analysis.engine_pool import EnginePool
from app.analysis.opponent import candidate_width, select_opponent_move
from app.analysis.play import (
    assess_played_move,
    best_evaluation,
    build_playable_lines,
    choose_engine_move,
    parse_playable_board,
    parse_playable_move,
    terminal_evaluation,
)
from app.api.schemas import (
    EngineEvaluationRequest,
    EngineEvaluationResponse,
    EngineLineOut,
    EngineMoveRequest,
    EngineMoveResponse,
    OpponentMoveRequest,
    OpponentMoveResponse,
    PlayedMoveAssessment,
)
from app.core.config import settings
from app.core.types import EngineLine

router = APIRouter(tags=["engine"])

PLAY_MULTIPV = 3

_POOL_LOCK = threading.Lock()
_POOL: EnginePool | None = None
_OPPONENT_POOL: EnginePool | None = None


def _engine_pool() -> EnginePool:
    global _POOL
    with _POOL_LOCK:
        if _POOL is None:
            _POOL = EnginePool()
        return _POOL


def _opponent_pool() -> EnginePool:
    """A separate pool: opponent search settings never affect shared analysis."""

    global _OPPONENT_POOL
    with _POOL_LOCK:
        if _OPPONENT_POOL is None:
            _OPPONENT_POOL = EnginePool()
        return _OPPONENT_POOL


def _analyse(fen: str, multipv: int = 1) -> list[EngineLine]:
    # Interactive play must be reproducible across consecutive requests; clear
    # the engine's transposition table so hash history cannot reorder close lines.
    return _engine_pool().analyse(fen, settings.analysis.depth, multipv, fresh=True)


def _analyse_opponent(fen: str, target_elo: int) -> list[EngineLine]:
    return _opponent_pool().analyse(
        fen,
        settings.analysis.depth,
        candidate_width(target_elo),
        fresh=True,
    )


@router.post("/engine/opponent-move", response_model=OpponentMoveResponse)
def opponent_move(body: OpponentMoveRequest) -> OpponentMoveResponse:
    board = parse_playable_board(body.fen)
    lines = _analyse_opponent(board.fen(), body.target_elo)
    choice = select_opponent_move(board, lines, body.target_elo, body.seed)
    san = board.san(choice.move)
    board.push(choice.move)
    return OpponentMoveResponse(
        uci=choice.move.uci(),
        san=san,
        fen=board.fen(),
        target_elo=choice.target_elo,
        policy_version=choice.policy_version,
    )


@router.post("/engine/move", response_model=EngineMoveResponse)
def engine_move(body: EngineMoveRequest) -> EngineMoveResponse:
    board = parse_playable_board(body.fen)
    depth = settings.analysis.depth
    lines = _analyse(board.fen())
    move, score = choose_engine_move(board, lines)
    san = board.san(move)
    board.push(move)
    return EngineMoveResponse(uci=move.uci(), san=san, fen=board.fen(), score=score, depth=depth)


@router.post("/engine/evaluate", response_model=EngineEvaluationResponse)
def engine_evaluate(body: EngineEvaluationRequest) -> EngineEvaluationResponse:
    board = parse_playable_board(body.fen)
    depth = settings.analysis.depth
    lines = _analyse(board.fen(), PLAY_MULTIPV)
    playable_lines = build_playable_lines(board, lines, PLAY_MULTIPV)

    played_out: PlayedMoveAssessment | None = None
    if body.move is not None:
        played = parse_playable_move(board, body.move)
        best_move, best_score = choose_engine_move(board, lines)
        if played == best_move:
            after_score = best_score
        else:
            mover = board.turn
            after_board = board.copy(stack=False)
            after_board.push(played)
            if after_board.is_game_over():
                after_score = terminal_evaluation(after_board, mover)
            else:
                after_score = best_evaluation(_analyse(after_board.fen(), 1))
        cfg = settings.analysis
        assessment = assess_played_move(
            board,
            played,
            lines,
            after_score,
            excellent_max=cfg.excellent_max,
            good_max=cfg.good_max,
            inaccuracy_max=cfg.inaccuracy_max,
            mistake_max=cfg.mistake_max,
        )
        played_out = PlayedMoveAssessment(
            uci=assessment.uci,
            san=assessment.san,
            classification=assessment.classification,
            played_best=assessment.played_best,
            cp_loss=assessment.cp_loss,
            win_loss=assessment.win_loss,
            best_uci=assessment.best_uci,
            best_san=assessment.best_san,
        )

    return EngineEvaluationResponse(
        fen=board.fen(),
        side_to_move="white" if board.turn == chess.WHITE else "black",
        depth=depth,
        lines=[
            EngineLineOut(rank=line.rank, uci=line.uci, san=line.san, score=line.score)
            for line in playable_lines
        ],
        played=played_out,
    )


__all__ = ["router"]
