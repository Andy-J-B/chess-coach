import chess
import pytest
from app.analysis.play import (
    assess_played_move,
    best_evaluation,
    build_playable_lines,
    choose_engine_move,
    parse_playable_board,
    parse_playable_move,
    terminal_evaluation,
)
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


def test_parse_playable_move_accepts_uci_and_san_and_rejects_illegal():
    board = chess.Board(START_FEN)
    assert parse_playable_move(board, "e2e4").uci() == "e2e4"
    assert parse_playable_move(board, "Nf3").uci() == "g1f3"
    with pytest.raises(ValidationFailed, match="not legal"):
        parse_playable_move(board, "e7e5")
    with pytest.raises(ValidationFailed, match="Invalid move"):
        parse_playable_move(board, "not-a-move")


def test_build_playable_lines_returns_ranked_san_moves_and_skips_bad_lines():
    board = chess.Board(START_FEN)
    lines = [
        EngineLine(rank=1, score=EvalScore(cp=24), pv_uci=["e2e4", "e7e5"]),
        EngineLine(rank=2, score=EvalScore(cp=18), pv_uci=["d2d4"]),
        EngineLine(rank=3, score=EvalScore(cp=10), pv_uci=["not-a-move"]),
        EngineLine(rank=4, score=EvalScore(cp=5), pv_uci=["g1f3"]),
    ]
    playable = build_playable_lines(board, lines, limit=3)
    assert [(line.rank, line.uci, line.san, line.score.cp) for line in playable] == [
        (1, "e2e4", "e4", 24),
        (2, "d2d4", "d4", 18),
        (3, "g1f3", "Nf3", 5),
    ]


def test_best_evaluation_requires_lines():
    assert best_evaluation([EngineLine(rank=1, score=EvalScore(cp=12), pv_uci=["e2e4"])]).cp == 12
    with pytest.raises(EngineUnavailable):
        best_evaluation([])


def test_assess_played_move_marks_best_and_rates_losses():
    board = chess.Board(START_FEN)
    lines = [EngineLine(rank=1, score=EvalScore(cp=100), pv_uci=["e2e4"])]
    best = assess_played_move(
        board,
        parse_playable_move(board, "e2e4"),
        lines,
        EvalScore(cp=-500),
        excellent_max=2.0,
        good_max=5.0,
        inaccuracy_max=10.0,
        mistake_max=20.0,
    )
    assert best.played_best is True
    assert best.classification == "best"
    assert best.cp_loss == 0
    assert best.win_loss == 0.0

    lines = [EngineLine(rank=1, score=EvalScore(cp=100), pv_uci=["d2d4"])]
    blunder = assess_played_move(
        board,
        parse_playable_move(board, "e2e4"),
        lines,
        EvalScore(cp=-500),
        excellent_max=2.0,
        good_max=5.0,
        inaccuracy_max=10.0,
        mistake_max=20.0,
    )
    assert blunder.played_best is False
    assert blunder.classification == "blunder"
    assert blunder.cp_loss == 600
    assert blunder.best_san == "d4"
    assert blunder.san == "e4"


def test_terminal_evaluation_handles_checkmate_and_draw():
    board = chess.Board()
    for uci in ["f2f3", "e7e5", "g2g4", "d8h4"]:
        board.push_uci(uci)
    score = terminal_evaluation(board, chess.BLACK)
    assert score.mate == -1
    assert score.cp == -9999

    stalemate = chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
    assert terminal_evaluation(stalemate, chess.WHITE) == EvalScore(cp=0, mate=None)
