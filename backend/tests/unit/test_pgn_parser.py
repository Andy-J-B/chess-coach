import json
from pathlib import Path

import chess
import pytest
from app.core.errors import ValidationFailed
from app.ingestion.chesscom_client import ChessComGame
from app.ingestion.pgn_parser import SkipGame, parse_game

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "chesscom"


def load_games(month: str = "2026_11") -> list[ChessComGame]:
    data = json.loads((FIXTURES / f"{month}.json").read_text())
    return [ChessComGame.model_validate(g) for g in data["games"]]


def test_parse_replays_every_move_and_stores_clocks():
    game = load_games()[0]
    parsed = parse_game(game, "fixture_user")
    assert parsed.user_color in {"white", "black"}
    assert len(parsed.moves) == 16
    board = chess.Board()
    for move in parsed.moves:
        assert move.fen_before == board.fen()
        board.push_uci(move.uci)
        assert move.fen_after == board.fen()
        assert move.clock_ms_after is not None
        assert move.time_spent_ms is not None and move.time_spent_ms >= 0


def test_time_spent_respects_increment():
    game = load_games()[0]
    parsed = parse_game(game, "fixture_user")
    assert parsed.time_control == "180+2"
    # Every move should be plausible: spent < base + increments so far.
    assert sum(m.time_spent_ms or 0 for m in parsed.moves) < 180_000 + 2_000 * len(parsed.moves)


def test_daily_game_has_no_clock_data():
    games = load_games()
    daily = next(g for g in games if g.time_class == "daily")
    parsed = parse_game(daily, "fixture_user")
    assert all(m.clock_ms_after is None for m in parsed.moves)
    assert all(m.time_spent_ms is None for m in parsed.moves)


def test_custom_start_and_variants_are_skipped():
    games = load_games()
    custom = next(g for g in games if g.initial_setup)
    with pytest.raises(SkipGame) as exc:
        parse_game(custom, "fixture_user")
    assert exc.value.reason == "custom_start_position"

    variant = next(g for g in games if g.rules == "chess960")
    with pytest.raises(SkipGame) as exc:
        parse_game(variant, "fixture_user")
    assert exc.value.reason.startswith("unsupported_rules")


def test_user_result_mapping():
    games = load_games()
    outcomes = {
        parse_game(g, "fixture_user").user_result
        for g in games
        if g.initial_setup is None and g.rules == "chess"
    }
    assert outcomes <= {"win", "loss", "draw"}
    assert "win" in outcomes and "loss" in outcomes and "draw" in outcomes


def test_case_insensitive_username_and_eco():
    game = load_games()[0]
    parsed = parse_game(game, "FIXTURE_USER")
    assert parsed.user_color == "white"
    assert parsed.eco is not None
    assert parsed.opening_name


def test_unknown_user_in_game_raises():
    game = load_games()[0]
    with pytest.raises(ValidationFailed):
        parse_game(game, "somebody_else")
