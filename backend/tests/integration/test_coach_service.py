from __future__ import annotations

import json

import chess
import pytest
from app.coach.service import _CALLS, TEMPLATE_MODEL, RateLimiter, explain_move, explain_profile
from app.core.config import settings
from app.core.errors import ValidationFailed
from app.db.models import (
    CoachExplanationRow,
    Game,
    Move,
    MoveTag,
    SkillScore,
    WeaknessProfile,
)
from sqlalchemy import select

START = chess.Board().fen()
VALID_MOVE = {
    "headline": "e4 was a blunder",
    "what_happened": "e4 dropped your winning chances from 55% to 35%.",
    "what_was_better": "The engine preferred d4, starting the line d4 d5.",
    "lesson": "Scan forcing captures first.",
    "drill_tag": "fork",
}
INVALID_MOVE = {
    **VALID_MOVE,
    "what_was_better": "The engine preferred Nf6 instead.",
}
VALID_PROFILE = {
    "summary": "Your most costly pattern is missed forks.",
    "priorities": [
        {
            "title": "Missed forks",
            "why": "It appears 4 times in 40 opportunities.",
            "practice": "Scan captures before quiet moves.",
        }
    ],
}


class FakeClient:
    provider = "fake"
    model = "fake-model"

    def __init__(self, *responses: str) -> None:
        self.responses = list(responses)
        self.calls = 0

    def complete(self, system: str, user: str) -> str:
        self.calls += 1
        index = min(self.calls - 1, len(self.responses) - 1)
        return self.responses[index]


class OtherProviderClient(FakeClient):
    provider = "other"


@pytest.fixture(autouse=True)
def _clear_rate_limit():
    _CALLS.clear()
    yield
    _CALLS.clear()


@pytest.fixture(autouse=True)
def _no_live_llm_keys(monkeypatch):
    monkeypatch.setattr(settings, "openrouter_api_key", None)
    monkeypatch.setattr(settings, "anthropic_api_key", None)


def _game(db, user) -> Game:
    game = Game(
        user_id=user.id,
        chesscom_uuid="coach-game",
        pgn="1. e4 e5",
        time_class="blitz",
        time_control="180+2",
        rated=True,
        rules="chess",
        user_color="white",
        white_username="testuser",
        black_username="opponent",
        white_rating=1500,
        black_rating=1500,
        user_result="loss",
        termination="checkmate",
    )
    db.add(game)
    db.flush()
    return game


def _move(db, game, **overrides) -> Move:
    values = {
        "game_id": game.id,
        "ply": 1,
        "color": "white",
        "san": "e4",
        "uci": "e2e4",
        "fen_before": START,
        "fen_after": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1",
        "eval_before_cp": 20,
        "eval_after_cp": -250,
        "best_uci": "d2d4",
        "best_pv_uci": ["d2d4", "d7d5"],
        "win_before": 55.0,
        "win_after": 35.0,
        "win_loss": 20.0,
        "accuracy": 30.0,
        "classification": "blunder",
        "phase": "opening",
        "time_spent_ms": 4000,
        "clock_ms_after": 176_000,
        "is_user_move": True,
    }
    values.update(overrides)
    move = Move(**values)
    db.add(move)
    db.flush()
    db.add(MoveTag(move_id=move.id, tag="fork", role="mistake_cause", details={}))
    db.flush()
    db.refresh(move)
    return move


def _profile(db, user, move: Move) -> None:
    db.add(
        WeaknessProfile(
            user_id=user.id,
            scope_key="all",
            window_games=20,
            items=[
                {
                    "key": "tag:missed_fork",
                    "category": "tactic",
                    "label": "Missed forks",
                    "occurrences": 4,
                    "sample_size": 40,
                    "rate": 0.1,
                    "avg_win_loss": 12.0,
                    "severity": 1.2,
                    "example_move_ids": [move.id],
                    "low_confidence": False,
                }
            ],
        )
    )
    db.add(
        SkillScore(
            user_id=user.id,
            scope_key="all",
            window_games=20,
            dimensions=[
                {
                    "key": "tactics",
                    "score": 52.0,
                    "sample_size": 120,
                    "confidence": "medium",
                    "components": {"blunder_rate": 4.0},
                }
            ],
        )
    )
    db.flush()


def test_valid_llm_output_is_used_and_cached(db, user):
    game = _game(db, user)
    move = _move(db, game)
    client = FakeClient(json.dumps(VALID_MOVE))

    first = explain_move(db, move, client=client)
    assert first.used_fallback is False
    assert first.validated is True
    assert first.cached is False
    assert first.headline == "e4 was a blunder"
    assert client.calls == 1
    row = db.scalar(select(CoachExplanationRow))
    assert row is not None
    assert row.provider == "fake"
    assert row.model == "fake-model"

    second = explain_move(db, move, client=client)
    assert second.cached is True
    assert second.used_fallback is False
    assert client.calls == 1


def test_cache_key_separates_providers_with_the_same_model(db, user):
    game = _game(db, user)
    move = _move(db, game)
    first_client = FakeClient(json.dumps(VALID_MOVE))
    second_client = OtherProviderClient(json.dumps(VALID_MOVE))

    first = explain_move(db, move, client=first_client)
    second = explain_move(db, move, client=second_client)

    assert first.cached is False
    assert second.cached is False
    assert first_client.calls == 1
    assert second_client.calls == 1


def test_invalid_llm_output_is_retried_then_replaced_by_fallback(db, user):
    game = _game(db, user)
    move = _move(db, game)
    client = FakeClient(json.dumps(INVALID_MOVE))

    result = explain_move(db, move, client=client)

    assert client.calls == 2
    assert result.used_fallback is True
    assert result.validated is False
    assert "d4" in result.what_was_better


def test_no_api_key_returns_template_without_llm(db, user, monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", None)
    game = _game(db, user)
    move = _move(db, game)

    result = explain_move(db, move)

    assert result.used_fallback is True
    assert result.validated is True
    assert "55%" in result.what_happened
    assert result.drill_tag == "fork"


def test_only_explainable_classifications_are_allowed(db, user):
    game = _game(db, user)
    move = _move(db, game, classification="good")

    with pytest.raises(ValidationFailed):
        explain_move(db, move, client=FakeClient("{}"))


def test_profile_uses_valid_llm_output(db, user):
    game = _game(db, user)
    move = _move(db, game)
    _profile(db, user, move)
    client = FakeClient(json.dumps(VALID_PROFILE))

    result = explain_profile(db, user, client=client)

    assert result.used_fallback is False
    assert result.headline == "Missed forks"
    assert result.what_happened == VALID_PROFILE["summary"]
    assert "Scan captures" in result.lesson
    assert client.calls == 1


def test_profile_without_key_falls_back_to_template(db, user, monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", None)
    game = _game(db, user)
    move = _move(db, game)
    _profile(db, user, move)

    result = explain_profile(db, user)

    assert result.used_fallback is True
    assert "fork" in (result.what_happened + result.headline).lower()
    assert "20 games" in result.what_happened


def test_template_fallback_is_cached_under_template_model(db, user, monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", None)
    game = _game(db, user)
    move = _move(db, game)

    explain_move(db, move)

    row = db.scalar(select(CoachExplanationRow))
    assert row is not None
    assert row.provider == "template"
    assert row.model == TEMPLATE_MODEL


def test_rate_limiter_window():
    limiter = RateLimiter(2)
    assert limiter.allow(1, now=0.0) is True
    assert limiter.allow(1, now=1.0) is True
    assert limiter.allow(1, now=2.0) is False
    assert limiter.allow(2, now=2.0) is True
    assert limiter.allow(1, now=3700.0) is True
