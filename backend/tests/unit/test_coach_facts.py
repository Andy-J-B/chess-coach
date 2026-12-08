from __future__ import annotations

import chess
from app.coach.facts import build_move_facts
from app.db.models import Move, MoveTag

START = chess.Board().fen()
AFTER_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"


def _move(**overrides) -> Move:
    values = {
        "game_id": 1,
        "ply": 1,
        "color": "white",
        "san": "e4",
        "uci": "e2e4",
        "fen_before": START,
        "fen_after": AFTER_E4,
        "eval_before_cp": 20,
        "eval_before_mate": None,
        "eval_after_cp": -250,
        "eval_after_mate": None,
        "best_uci": "d2d4",
        "best_pv_uci": ["d2d4", "d7d5", "g1f3"],
        "win_before": 55.0,
        "win_after": 35.0,
        "win_loss": 20.0,
        "classification": "blunder",
        "phase": "opening",
        "time_spent_ms": 4000,
        "clock_ms_after": 176_000,
        "is_user_move": True,
    }
    values.update(overrides)
    move = Move(**values)
    move.tags = [
        MoveTag(tag="fork", role="mistake_cause", details={"piece": "queen"}),
        MoveTag(tag="time_trouble", role="context", details={}),
    ]
    return move


def test_white_move_facts_keep_user_pov_and_convert_san():
    facts = build_move_facts(None, _move(), refutation_pv=["e7e5", "g1f3"])

    assert facts.side_to_move == "white"
    assert facts.move_number == 1
    assert facts.played_san == "e4"
    assert facts.best_san == "d4"
    assert facts.eval_before_user_pov_cp == 20
    assert facts.eval_after_user_pov_cp == -250
    assert facts.win_pct_before == 55.0
    assert facts.win_pct_after == 35.0
    assert facts.best_line_san == ["d4", "d5", "Nf3"]
    assert facts.refutation_line_san == ["e5", "Nf3"]
    assert facts.in_time_trouble is True
    assert "e4" in facts.allowed_san_tokens
    assert "d4" in facts.allowed_san_tokens
    assert "e5" in facts.allowed_san_tokens


def test_black_move_facts_flip_eval_sign_and_move_number():
    facts = build_move_facts(
        None,
        _move(
            ply=2,
            color="black",
            san="e5",
            uci="e7e5",
            fen_before=AFTER_E4,
            fen_after="rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2",
            eval_before_cp=20,
            eval_after_cp=-300,
            best_uci="c7c5",
            best_pv_uci=["c7c5", "g1f3"],
            win_before=45.0,
            win_after=25.0,
        ),
        refutation_pv=["g1f3", "b8c6"],
    )

    assert facts.side_to_move == "black"
    assert facts.move_number == 1
    assert facts.eval_before_user_pov_cp == -20
    assert facts.eval_after_user_pov_cp == 300
    assert facts.best_san == "c5"
    assert facts.refutation_line_san == ["Nf3", "Nc6"]


def test_facts_replay_best_line_for_material_balance():
    facts = build_move_facts(
        None,
        _move(
            fen_before="4k3/8/8/8/8/8/4q3/4K2R w K - 0 1",
            san="Rh2",
            uci="h1h2",
            fen_after="4k3/8/8/8/8/8/4q3/4K3 b - - 1 1",
            best_uci="e1e2",
            best_pv_uci=["e1e2"],
        ),
        refutation_pv=[],
    )

    assert facts.material_balance_before == -4
    assert facts.material_balance_after_best_line == 5


def test_facts_fall_back_to_win_probability_when_win_pct_is_missing():
    facts = build_move_facts(
        None,
        _move(win_before=None, win_after=None, win_loss=None),
        refutation_pv=[],
    )

    assert 0.0 <= facts.win_pct_before <= 100.0
    assert facts.win_loss >= 0.0


def test_illegal_best_move_produces_empty_san_without_crashing():
    facts = build_move_facts(None, _move(best_uci="a1a8"), refutation_pv=[])
    assert facts.best_san == ""


def test_tags_keep_role_and_details():
    facts = build_move_facts(None, _move(), refutation_pv=[])
    assert facts.tags[0].tag == "fork"
    assert facts.tags[0].role == "mistake_cause"
    assert facts.tags[0].details == {"piece": "queen"}
