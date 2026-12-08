from __future__ import annotations

import pytest
from app.scoring.dimensions import (
    endgame_metrics,
    opening_metrics,
    overall_accuracy_metrics,
    tactics_metrics,
    time_metrics,
)
from app.scoring.rows import GameRow, MoveRow, TagRow, Window, flip_window
from app.scoring.service import _confidence


def _move(
    *,
    id: int,
    game_id: int = 1,
    ply: int,
    color: str = "white",
    is_user_move: bool = True,
    classification: str | None = "good",
    accuracy: float | None = 90.0,
    phase: str | None = "middlegame",
    win_before: float | None = 50.0,
    win_after: float | None = 50.0,
    win_loss: float | None = 0.0,
    eval_before_cp: int | None = 0,
    second_best_cp: int | None = None,
    time_spent_ms: int | None = None,
    tags: tuple[TagRow, ...] = (),
) -> MoveRow:
    return MoveRow(
        id=id,
        game_id=game_id,
        ply=ply,
        color=color,
        is_user_move=is_user_move,
        classification=classification,
        accuracy=accuracy,
        phase=phase,
        win_before=win_before,
        win_after=win_after,
        win_loss=win_loss,
        eval_before_cp=eval_before_cp,
        eval_after_cp=eval_before_cp,
        second_best_cp=second_best_cp,
        time_spent_ms=time_spent_ms,
        tags=tags,
    )


def _game(
    *,
    id: int = 1,
    result: str = "win",
    accuracy_white: float | None = 80.0,
    accuracy_black: float | None = 70.0,
    opening_eval: int | None = 0,
    trouble_ply: int | None = None,
    termination: str = "checkmate",
    final_phase: str = "endgame",
) -> GameRow:
    return GameRow(
        id=id,
        user_color="white",
        user_rating=1500,
        opponent_rating=1500,
        result=result,
        termination=termination,
        time_class="blitz",
        accuracy_white=accuracy_white,
        accuracy_black=accuracy_black,
        opening_eval_ply20_user_pov=opening_eval,
        time_trouble_entered_ply=trouble_ply,
        final_phase=final_phase,
        endgame_type=None,
    )


def test_tactics_metrics_and_score_inputs():
    window = Window(
        games=(_game(),),
        moves=(
            _move(id=1, ply=1, eval_before_cp=100, second_best_cp=0),
            _move(id=2, ply=3, eval_before_cp=200, second_best_cp=0, win_loss=0.0),
            _move(id=3, ply=5, eval_before_cp=0, second_best_cp=0),
            _move(
                id=4,
                ply=7,
                classification="blunder",
                tags=(TagRow(tag="hung_piece", role="mistake_cause"),),
            ),
        ),
    )
    metrics = tactics_metrics(window)
    assert metrics["blunder_rate"] == pytest.approx(25.0)
    assert metrics["hung_piece_rate"] == pytest.approx(25.0)
    assert metrics["tactic_opportunities"] == 1.0
    assert metrics["opportunity_conversion"] == 1.0


def test_tactics_conversion_requires_a_large_second_best_gap():
    window = Window(
        games=(_game(),),
        moves=(
            _move(id=1, ply=1, eval_before_cp=140, second_best_cp=0),
            _move(id=2, ply=3, eval_before_cp=-160, second_best_cp=0, color="black"),
        ),
    )
    metrics = tactics_metrics(window)
    assert metrics["tactic_opportunities"] == 1.0


def test_opening_metrics():
    window = Window(
        games=(_game(id=1, opening_eval=0), _game(id=2, opening_eval=100)),
        moves=(
            _move(id=1, game_id=1, ply=1, phase="opening", accuracy=80.0),
            _move(id=2, game_id=2, ply=1, phase="opening", accuracy=90.0),
            _move(
                id=3,
                game_id=2,
                ply=2,
                phase="opening",
                accuracy=70.0,
                tags=(TagRow(tag="opening_deviation", role="mistake_cause"),),
            ),
        ),
    )
    metrics = opening_metrics(window)
    assert metrics["accuracy"] == pytest.approx((80 + 90 + 70) / 3)
    assert metrics["eval_ply20"] == pytest.approx(50.0)
    assert metrics["deviation_rate"] == pytest.approx(0.5)
    assert metrics["opening_moves"] == 3.0


def test_endgame_conversion_and_hold_rates():
    window = Window(
        games=(
            _game(id=1, result="win"),
            _game(id=2, result="loss"),
            _game(id=3, result="draw"),
        ),
        moves=(
            _move(id=1, game_id=1, ply=9, phase="endgame", win_before=80.0, accuracy=70.0),
            _move(id=2, game_id=2, ply=9, phase="endgame", win_before=20.0, accuracy=80.0),
            _move(id=3, game_id=3, ply=9, phase="endgame", win_before=40.0, accuracy=None),
        ),
    )
    metrics = endgame_metrics(window)
    assert metrics["endgame_games"] == 3.0
    assert metrics["conversion_games"] == 1.0
    assert metrics["conversion_rate"] == 1.0
    assert metrics["hold_games"] == 1.0
    assert metrics["hold_rate"] == 0.0
    assert metrics["accuracy"] == pytest.approx(75.0)


def test_time_metrics_split_trouble_moves_and_detect_timeout_losses():
    window = Window(
        games=(
            _game(id=1, result="loss", termination="timeout", trouble_ply=5),
            _game(id=2, result="win"),
        ),
        moves=(
            _move(id=1, game_id=1, ply=1, classification="good", win_before=60.0),
            _move(id=2, game_id=1, ply=3, classification="good", win_before=60.0),
            _move(id=3, game_id=1, ply=5, classification="blunder", win_before=60.0),
            _move(id=4, game_id=1, ply=7, classification="blunder", win_before=60.0),
            _move(id=5, game_id=2, ply=1, classification="good"),
        ),
    )
    metrics = time_metrics(window)
    assert metrics["trouble_fraction"] == pytest.approx(0.5)
    assert metrics["trouble_blunder_rate"] == pytest.approx(100.0)
    assert metrics["outside_blunder_rate"] == pytest.approx(0.0)
    assert metrics["timeout_loss_rate"] == pytest.approx(0.5)


def test_overall_accuracy_uses_per_game_stats():
    window = Window(games=(_game(id=1), _game(id=2, accuracy_white=90.0)), moves=())
    metrics = overall_accuracy_metrics(window)
    assert metrics["accuracy"] == pytest.approx(85.0)
    assert metrics["accuracy_games"] == 2.0


def test_flip_window_swaps_perspective_and_win_percentages():
    window = Window(
        games=(_game(id=1, result="win", opening_eval=50),),
        moves=(_move(id=1, ply=1, win_before=70.0, win_after=60.0),),
    )
    flipped = flip_window(window)
    game = flipped.games[0]
    move = flipped.moves[0]
    assert game.user_color == "black"
    assert game.result == "loss"
    assert game.opening_eval_ply20_user_pov == -50
    assert move.is_user_move is False
    assert move.win_before == pytest.approx(30.0)
    assert move.win_after == pytest.approx(40.0)


def test_confidence_is_low_under_twenty_games():
    window = Window(games=tuple(_game(id=i) for i in range(10)), moves=())
    sample, confidence = _confidence(
        "overall_accuracy", window, {"accuracy": 80.0, "accuracy_games": 10.0}
    )
    assert sample == 10
    assert confidence == "low"
