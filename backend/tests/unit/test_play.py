import chess
import pytest
from app.analysis.play import choose_engine_move, parse_playable_board
from app.core.errors import EngineUnavailable, ValidationFailed
from app.core.types import EngineLine, EvalScore

START_FEN = chess.Board().fen()
MATE_FEN = "7k/6Q1/6K1/8/8/8/8/8 b - - 0 1"


def test_parse_playable_board_accepts_normal_position():
    board = parse_playable_board(START_FEN)
    assert board.fen() == START_FEN


def test_parse_playable_board_rejects_invalid_fen():
    with pytest.raises(ValidationFailed, match="Invalid FEN"):
        parse_playable_board("not a fen")


def test_parse_playable_board_rejects_finished_position():
    with pytest.raises(ValidationFailed, match="already over"):
        parse_playable_board(MATE_FEN)


def test_choose_engine_move_uses_rank_one_and_returns_white_pov_score():
    board = chess.Board(START_FEN)
    lines = [
        EngineLine(rank=2, score=EvalScore(cp=-10), pv_uci=["d2d4"]),
        EngineLine(rank=1, score=EvalScore(cp=24), pv_uci=["e2e4", "e7e5"]),
    ]
    move, score = choose_engine_move(board, lines)
    assert move.uci() == "e2e4"
    assert score.cp == 24


def test_choose_engine_move_rejects_missing_or_illegal_lines():
    board = chess.Board(START_FEN)
    with pytest.raises(EngineUnavailable):
        choose_engine_move(board, [])
    with pytest.raises(EngineUnavailable):
        choose_engine_move(board, [EngineLine(rank=1, score=EvalScore(cp=0), pv_uci=[])])
    with pytest.raises(EngineUnavailable):
        choose_engine_move(board, [EngineLine(rank=1, score=EvalScore(cp=0), pv_uci=["e7e5"])])
    with pytest.raises(EngineUnavailable):
        choose_engine_move(
            board, [EngineLine(rank=1, score=EvalScore(cp=0), pv_uci=["not-a-move"])]
        )
