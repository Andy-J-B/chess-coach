from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from app.db.models import Game, GameStats, Move, SkillScore
from app.scoring.service import compute_skills, load_scores, run
from sqlalchemy import func, select

DIMENSION_KEYS = {
    "tactics",
    "opening",
    "endgame",
    "time_management",
    "overall_accuracy",
}


def _seed(db, user, count: int, time_class: str = "blitz", start_day: int = 0) -> list[int]:
    ids: list[int] = []
    for index in range(count):
        result = "win" if index % 2 == 0 else "loss"
        game = Game(
            user_id=user.id,
            chesscom_uuid=f"scoring-{time_class}-{start_day}-{index}",
            pgn="1. e4 e5",
            time_class=time_class,
            time_control="180+2",
            rated=True,
            rules="chess",
            user_color="white",
            white_username="testuser",
            black_username="opponent",
            white_rating=1500,
            black_rating=1500,
            user_result=result,
            termination="checkmate",
            end_time=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=start_day + index),
        )
        db.add(game)
        db.flush()
        ids.append(game.id)

        for ply in range(1, 13):
            color = "white" if ply % 2 else "black"
            if ply <= 4:
                phase = "opening"
                win_before = 50.0
            elif ply <= 8:
                phase = "middlegame"
                win_before = 50.0
            else:
                phase = "endgame"
                win_before = 80.0 if result == "win" else 20.0
            db.add(
                Move(
                    game_id=game.id,
                    ply=ply,
                    color=color,
                    san="e4" if color == "white" else "e5",
                    uci="e2e4" if color == "white" else "e7e5",
                    fen_before="start",
                    fen_after="start",
                    eval_before_cp=50 if color == "white" else -50,
                    eval_after_cp=50 if color == "white" else -50,
                    second_best_cp=0,
                    win_before=win_before,
                    win_after=win_before,
                    win_loss=0.0,
                    accuracy=80.0,
                    classification="good",
                    phase=phase,
                    is_user_move=color == "white",
                )
            )
        db.add(
            GameStats(
                game_id=game.id,
                accuracy_white=80.0,
                accuracy_black=75.0,
                blunders_user=0,
                mistakes_user=0,
                inaccuracies_user=0,
                opening_eval_ply20_user_pov=10,
                time_trouble_entered_ply=9,
                final_phase="endgame",
            )
        )
    db.flush()
    return ids


@pytest.mark.integration
def test_compute_skills_returns_contract_shape(db, user):
    _seed(db, user, 60)
    scores = compute_skills(db, user.id, "all", window=60)

    assert {score.key for score in scores} == DIMENSION_KEYS
    for score in scores:
        assert 0.0 <= score.score <= 100.0
        assert score.sample_size > 0
        assert score.components
        assert score.confidence in {"low", "medium", "high"}
        assert score.trend is None  # window covers all games, no previous window
    by_key = {score.key: score for score in scores}
    assert by_key["tactics"].confidence == "high"
    assert by_key["tactics"].sample_size == 360
    assert by_key["tactics"].baseline_estimated is False
    assert "opponents rated" in (by_key["tactics"].baseline_source or "")
    # Time management has no opponent-relative baseline.
    assert by_key["time_management"].baseline_estimated is True


@pytest.mark.integration
def test_trend_compares_previous_window(db, user):
    _seed(db, user, 4)
    scores = compute_skills(db, user.id, "all", window=2)
    assert all(score.trend is not None for score in scores)


@pytest.mark.integration
def test_under_twenty_games_is_always_low_confidence(db, user):
    _seed(db, user, 10)
    scores = compute_skills(db, user.id, "all", window=50)
    assert scores
    assert all(score.confidence == "low" for score in scores)


@pytest.mark.integration
def test_run_persists_all_scopes(db, user):
    blitz_ids = _seed(db, user, 6, time_class="blitz")
    rapid_ids = _seed(db, user, 6, time_class="rapid", start_day=10)

    run(db, user.id, blitz_ids + rapid_ids)

    total = db.scalar(select(func.count()).select_from(SkillScore))
    assert total == 3
    assert {score.key for score in load_scores(db, user.id, "all")} == DIMENSION_KEYS
    assert load_scores(db, user.id, "blitz")
    assert load_scores(db, user.id, "rapid")
