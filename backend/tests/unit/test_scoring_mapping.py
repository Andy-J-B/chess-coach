from __future__ import annotations

import pytest
from app.scoring.mapping import (
    ANCHORS,
    overall_accuracy_score,
    piecewise_linear,
    score_dimension,
    tactics_score,
)
from hypothesis import given
from hypothesis import strategies as st


def test_piecewise_linear_endpoints_and_midpoint():
    anchors = [(0.0, 100.0), (10.0, 0.0)]
    assert piecewise_linear(-5, anchors) == 100.0
    assert piecewise_linear(0, anchors) == 100.0
    assert piecewise_linear(5, anchors) == pytest.approx(50.0)
    assert piecewise_linear(10, anchors) == 0.0
    assert piecewise_linear(99, anchors) == 0.0


def test_piecewise_linear_rejects_non_increasing_anchors():
    with pytest.raises(ValueError):
        piecewise_linear(1, [(0, 0), (0, 1)])


@given(st.floats(min_value=0, max_value=40, allow_nan=False))
def test_more_blunders_never_raises_tactics_score(rate: float):
    base = {
        "blunder_rate": rate,
        "hung_piece_rate": 2.0,
        "opportunity_conversion": 0.6,
        "tactic_opportunities": 10.0,
    }
    better = {**base, "blunder_rate": rate / 2}
    assert tactics_score(better) >= tactics_score(base)
    assert 0.0 <= tactics_score(base) <= 100.0


@given(
    st.floats(min_value=0, max_value=40),
    st.floats(min_value=0, max_value=30),
    st.floats(min_value=0, max_value=1),
)
def test_tactics_score_is_bounded(blunder: float, hung: float, conversion: float):
    score = tactics_score(
        {
            "blunder_rate": blunder,
            "hung_piece_rate": hung,
            "opportunity_conversion": conversion,
            "tactic_opportunities": 5.0,
        }
    )
    assert 0.0 <= score <= 100.0


def test_tactics_score_renormalises_without_opportunities():
    no_opportunities = tactics_score(
        {
            "blunder_rate": 0.0,
            "hung_piece_rate": 0.0,
            "opportunity_conversion": 0.0,
            "tactic_opportunities": 0.0,
        }
    )
    assert no_opportunities == pytest.approx(100.0)


@given(
    st.floats(min_value=0, max_value=100),
    st.floats(min_value=-500, max_value=500),
    st.floats(min_value=0, max_value=1),
)
def test_opening_and_endgame_scores_are_bounded(accuracy: float, evaluation: float, rate: float):
    assert (
        0.0
        <= score_dimension(
            "opening",
            {"accuracy": accuracy, "eval_ply20": evaluation, "deviation_rate": rate},
        )
        <= 100.0
    )
    assert (
        0.0
        <= score_dimension(
            "endgame",
            {
                "accuracy": accuracy,
                "conversion_rate": rate,
                "hold_rate": rate,
                "conversion_games": 3.0,
                "hold_games": 3.0,
            },
        )
        <= 100.0
    )


@given(st.floats(min_value=0, max_value=100, allow_nan=False))
def test_accuracy_score_is_monotonic(accuracy: float):
    higher = min(100.0, accuracy + 1.0)
    assert overall_accuracy_score({"accuracy": higher}) >= overall_accuracy_score(
        {"accuracy": accuracy}
    )


def test_all_anchor_sets_are_monotonic():
    for name, anchors in ANCHORS.items():
        values = [raw for raw, _ in anchors]
        scores = [score for _, score in anchors]
        assert values == sorted(values), name
        assert 0.0 <= min(scores) <= max(scores) <= 100.0, name
