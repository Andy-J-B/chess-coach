from __future__ import annotations

import chess
import pytest
from app.core.chess_utils import fen_key
from app.core.types import EngineLine, EvalScore
from app.scenarios.srs import interval_days, next_box
from app.scenarios.validator import Draft, validate

START = chess.Board().fen()


class FakeCache:
    def __init__(self, lines: list[EngineLine]) -> None:
        self.lines = lines

    def get_or_compute(
        self, fens: list[str], depth: int | None = None
    ) -> dict[str, list[EngineLine]]:
        return {fen_key(fen): self.lines for fen in fens}


def _line(cp: int, *pv: str, mate: int | None = None) -> EngineLine:
    return EngineLine(rank=1, score=EvalScore(cp=cp, mate=mate), pv_uci=list(pv))


def _draft(**overrides) -> Draft:
    values = {
        "fen": START,
        "side_to_move": "white",
        "scenario_type": "blunder_fix",
        "goal": "find_best_move",
        "theme_tags": ("fork",),
        "source_game_id": 1,
        "source_ply": 2,
        "played_uci": "a2a3",
        "played_win_after": 30.0,
        "eval_before_cp": 0,
        "rating": 1500,
    }
    values.update(overrides)
    return Draft(**values)


def test_accepted_moves_are_within_three_win_percent():
    cache = FakeCache(
        [
            _line(100, "e2e4"),
            _line(80, "d2d4"),
            _line(0, "g1f3"),
        ]
    )
    validated = validate(_draft(), cache=cache, depth=18)
    assert validated is not None
    assert validated.accepted_moves == ["e2e4", "d2d4"]
    assert validated.solution_pv_uci == ["e2e4"]
    assert validated.hint["level1"].startswith("Look for a fork")
    assert validated.hint["level2"] == "Move the pawn from e2."


def test_rejects_open_positions_with_too_many_accepted_moves():
    cache = FakeCache([_line(0, uci) for uci in ["e2e4", "d2d4", "g1f3", "b1c3"]])
    assert validate(_draft(), cache=cache, depth=18) is None


def test_conversion_goals_allow_many_accepted_moves():
    cache = FakeCache([_line(0, uci) for uci in ["e2e4", "d2d4", "g1f3", "b1c3"]])
    validated = validate(
        _draft(goal="convert_advantage", scenario_type="endgame_drill"),
        cache=cache,
        depth=18,
    )
    assert validated is not None
    assert len(validated.accepted_moves) == 4


def test_rejects_when_the_best_move_is_not_clearly_better_than_played():
    cache = FakeCache([_line(0, "e2e4")])
    assert validate(_draft(played_win_after=45.0), cache=cache, depth=18) is None


def test_force_mate_requires_a_short_mate():
    cache = FakeCache([_line(10000, "e2e4", mate=3)])
    assert (
        validate(_draft(goal="force_mate", scenario_type="missed_tactic"), cache=cache, depth=18)
        is not None
    )
    long_mate = FakeCache([_line(10000, "e2e4", mate=6)])
    assert (
        validate(
            _draft(goal="force_mate", scenario_type="missed_tactic"),
            cache=long_mate,
            depth=18,
        )
        is None
    )


def test_rejects_trivial_positions_unless_converting():
    cache = FakeCache([_line(0, "e2e4")])
    assert validate(_draft(eval_before_cp=900), cache=cache, depth=18) is None
    assert (
        validate(
            _draft(eval_before_cp=900, goal="convert_advantage", scenario_type="endgame_drill"),
            cache=cache,
            depth=18,
        )
        is not None
    )


def test_solution_pv_is_trimmed_and_must_replay():
    cache = FakeCache(
        [_line(0, "e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "a7a6", "b5a4", "g8f6", "e1g1")]
    )
    validated = validate(_draft(), cache=cache, depth=18)
    assert validated is not None
    assert len(validated.solution_pv_uci) == 8
    board = chess.Board(START)
    for uci in validated.solution_pv_uci:
        board.push(chess.Move.from_uci(uci))


def test_difficulty_is_clamped_and_uses_the_documented_signals():
    cache = FakeCache([_line(0, "e2e4"), _line(0, "d2d4")])
    validated = validate(
        _draft(rating=1900, theme_tags=("discovered_attack",)),
        cache=cache,
        depth=18,
    )
    assert validated is not None
    assert 1 <= validated.difficulty <= 5


def test_srs_box_transitions_and_intervals():
    assert next_box(1, True) == 2
    assert next_box(4, True) == 5
    assert next_box(5, True) == 5
    assert next_box(3, False) == 1
    assert [interval_days(box) for box in range(1, 6)] == [0, 1, 3, 7, 21]


@pytest.mark.parametrize("goal", ["find_best_move", "win_material"])
def test_gap_rule_applies_to_non_conversion_goals(goal: str):
    cache = FakeCache([_line(0, "e2e4")])
    assert validate(_draft(goal=goal, played_win_after=39.0), cache=cache, depth=18) is not None
