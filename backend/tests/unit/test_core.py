import math

import chess
import pytest
from app.core.chess_utils import fen_key, material_count, pv_to_san, uci_to_san
from app.core.types import EvalScore
from app.core.winprob import (
    classify,
    cp_loss,
    mate_to_cp,
    move_accuracy,
    to_mover_pov,
    win_pct,
    win_pct_from_score,
)


def test_win_pct_known_values():
    assert win_pct(0) == pytest.approx(50.0)
    assert win_pct(100) == pytest.approx(59.1, abs=0.1)
    assert win_pct(-100) == pytest.approx(40.9, abs=0.1)
    assert win_pct(100) + win_pct(-100) == pytest.approx(100.0)


def test_win_pct_clamped():
    assert win_pct(5000) == pytest.approx(win_pct(1000))
    assert win_pct(-5000) == pytest.approx(win_pct(-1000))


def test_mate_mapping_and_pov():
    assert mate_to_cp(2) == 9998
    assert mate_to_cp(-2) == -9998
    white_mate = EvalScore(cp=0, mate=3)
    assert win_pct_from_score(white_mate, chess.WHITE) > 95
    assert win_pct_from_score(white_mate, chess.BLACK) < 5
    black = to_mover_pov(EvalScore(cp=120), chess.BLACK)
    assert black.cp == -120
    assert to_mover_pov(EvalScore(cp=120), chess.WHITE).cp == 120


def test_accuracy_curve():
    assert move_accuracy(50, 50) == 100
    assert move_accuracy(50, 60) == 100
    assert 0 <= move_accuracy(60, 10) < 100
    assert move_accuracy(99, 0) >= 0


def test_cp_loss_capped_and_pov():
    assert cp_loss(EvalScore(cp=100), EvalScore(cp=0), chess.WHITE) == 100
    assert cp_loss(EvalScore(cp=0), EvalScore(cp=100), chess.WHITE) == 0
    assert cp_loss(EvalScore(cp=100), EvalScore(cp=0), chess.BLACK) == 0
    assert cp_loss(EvalScore(cp=0), EvalScore(cp=-5000), chess.WHITE) == 1000


def test_classification_thresholds():
    assert classify(5, True) == "best"
    assert classify(1, False) == "excellent"
    assert classify(3, False) == "good"
    assert classify(7, False) == "inaccuracy"
    assert classify(15, False) == "mistake"
    assert classify(25, False) == "blunder"


def test_fen_key_ignores_counters():
    fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    assert fen_key(fen) == "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -"
    assert fen_key(fen) == fen_key(fen.replace(" 0 1", " 4 9"))


def test_san_conversion():
    start = chess.STARTING_FEN
    assert uci_to_san(start, "e2e4") == "e4"
    assert pv_to_san(start, ["e2e4", "e7e5", "g1f3"]) == ["e4", "e5", "Nf3"]
    with pytest.raises(ValueError):
        uci_to_san(start, "e2e5")


def test_material_count():
    board = chess.Board()
    assert material_count(board) == 0
    board.remove_piece_at(chess.A8)  # black rook gone
    assert material_count(board) == 5


def test_math_is_finite():
    for cp in range(-2000, 2001, 250):
        assert math.isfinite(win_pct(cp))
