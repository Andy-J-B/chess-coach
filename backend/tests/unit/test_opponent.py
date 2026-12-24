import chess
import pytest
from app.analysis.opponent import (
    POLICY_VERSION,
    candidate_width,
    select_opponent_move,
    win_loss_temperature,
)
from app.core.errors import EngineUnavailable
from app.core.types import EngineLine, EvalScore


def _lines() -> list[EngineLine]:
    return [
        EngineLine(rank=1, score=EvalScore(cp=50), pv_uci=["e2e4"]),
        EngineLine(rank=2, score=EvalScore(cp=25), pv_uci=["d2d4"]),
        EngineLine(rank=3, score=EvalScore(cp=-150), pv_uci=["g1f3"]),
        EngineLine(rank=4, score=EvalScore(cp=-500), pv_uci=["g2g4"]),
        EngineLine(rank=5, score=EvalScore(cp=-900), pv_uci=["h2h3"]),
    ]


def test_candidate_width_and_temperature_favour_weaker_broad_choices() -> None:
    assert candidate_width(600) > candidate_width(2800)
    assert win_loss_temperature(600) > win_loss_temperature(2800)


def test_selection_is_legal_and_repeatable() -> None:
    board = chess.Board()
    first = select_opponent_move(board, _lines(), 1200, "game-seed")
    second = select_opponent_move(board, _lines(), 1200, "game-seed")

    assert first.move == second.move
    assert first.move in board.legal_moves
    assert first.policy_version == POLICY_VERSION
    assert first.target_elo == 1200


def test_selection_varies_when_seed_changes() -> None:
    board = chess.Board()
    moves = {
        select_opponent_move(board, _lines(), 800, f"game-seed-{index}").move.uci()
        for index in range(40)
    }
    assert len(moves) > 1


def test_higher_targets_make_less_severe_errors_on_average() -> None:
    board = chess.Board()
    losses: dict[int, float] = {}
    for target in (600, 1600, 2800):
        values: list[float] = []
        for index in range(400):
            choice = select_opponent_move(board, _lines(), target, f"seed-{index}")
            loss = {
                "e2e4": 0,
                "d2d4": 25,
                "g1f3": 200,
                "g2g4": 550,
                "h2h3": 950,
            }[choice.move.uci()]
            values.append(float(loss))
        losses[target] = sum(values) / len(values)

    assert losses[600] > losses[1600] > losses[2800]


def test_ignores_illegal_duplicate_and_invalid_engine_lines() -> None:
    board = chess.Board()
    lines = [
        EngineLine(rank=1, score=EvalScore(cp=10), pv_uci=["e2e4"]),
        EngineLine(rank=2, score=EvalScore(cp=500), pv_uci=["e2e4"]),
        EngineLine(rank=3, score=EvalScore(cp=900), pv_uci=["e7e5"]),
        EngineLine(rank=4, score=EvalScore(cp=900), pv_uci=["not-a-move"]),
    ]
    choice = select_opponent_move(board, lines, 2800, "seed-1234")
    assert choice.move.uci() == "e2e4"


def test_no_candidates_is_an_engine_error() -> None:
    with pytest.raises(EngineUnavailable):
        select_opponent_move(chess.Board(), [], 1000, "seed-1234")


def test_finished_position_is_rejected() -> None:
    board = chess.Board("7k/6Q1/6K1/8/8/8/8/8 b - - 0 1")
    with pytest.raises(EngineUnavailable):
        select_opponent_move(board, _lines(), 1000, "seed-1234")
