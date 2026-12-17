"""Play against Stockfish from any analysed position."""

from __future__ import annotations

import threading

from fastapi import APIRouter

from app.analysis.engine_pool import EnginePool
from app.analysis.play import choose_engine_move, parse_playable_board
from app.api.schemas import EngineMoveRequest, EngineMoveResponse
from app.core.config import settings
from app.core.types import EngineLine

router = APIRouter(tags=["engine"])

_POOL_LOCK = threading.Lock()
_POOL: EnginePool | None = None


def _engine_pool() -> EnginePool:
    global _POOL
    with _POOL_LOCK:
        if _POOL is None:
            _POOL = EnginePool()
        return _POOL


def _analyse(fen: str) -> list[EngineLine]:
    return _engine_pool().analyse(fen, settings.analysis.depth, 1)


@router.post("/engine/move", response_model=EngineMoveResponse)
def engine_move(body: EngineMoveRequest) -> EngineMoveResponse:
    board = parse_playable_board(body.fen)
    depth = settings.analysis.depth
    lines = _analyse(board.fen())
    move, score = choose_engine_move(board, lines)
    san = board.san(move)
    board.push(move)
    return EngineMoveResponse(uci=move.uci(), san=san, fen=board.fen(), score=score, depth=depth)


__all__ = ["router"]
