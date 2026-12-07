import shutil
from pathlib import Path

import chess
import pytest
from app.analysis.move_analyzer import run
from app.core.config import settings
from app.db.models import Game, Move
from sqlalchemy import select


def _has_stockfish() -> bool:
    return bool(shutil.which(settings.stockfish_path) or Path(settings.stockfish_path).exists())


@pytest.mark.integration
@pytest.mark.engine
def test_real_engine_analysis_populates_legal_best_moves(db, user, simple_game):
    if not _has_stockfish():
        pytest.skip("Stockfish not installed")
    run(db, user.id, [simple_game.id], depth=8)

    game = db.get(Game, simple_game.id)
    assert game is not None and game.ingest_status == "analyzed"
    moves = list(db.scalars(select(Move).where(Move.game_id == game.id).order_by(Move.ply)))
    assert len(moves) == 4
    for move in moves:
        assert move.eval_before_cp is not None
        assert move.best_uci is not None
        board = chess.Board(move.fen_before)
        assert chess.Move.from_uci(move.best_uci) in board.legal_moves
        assert move.classification in {
            "best",
            "excellent",
            "good",
            "inaccuracy",
            "mistake",
            "blunder",
        }
        assert move.phase in {"opening", "middlegame", "endgame"}
