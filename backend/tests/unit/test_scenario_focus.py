from __future__ import annotations

from app.scenarios.focus import focus_from_key, matches_scenario


def test_opening_focus_carries_eco_and_color():
    focus = focus_from_key("opening:B12:black")

    assert focus.category == "opening"
    assert focus.eco == "B12"
    assert focus.color == "black"
    assert focus.label == "opening B12 as black"
    assert "opening_deviation" in focus.tags


def test_tactic_focus_strips_role_prefix_and_keeps_role():
    focus = focus_from_key("tag:missed_fork", category="tactic")

    assert focus.category == "tactic"
    assert focus.motifs == frozenset({"fork"})
    assert focus.role == "missed_opportunity"
    assert focus.label == "fork"


def test_endgame_time_and_conversion_focuses():
    endgame = focus_from_key("endgame:rook", category="endgame")
    time_focus = focus_from_key("time:trouble", category="time")
    conversion = focus_from_key("conversion:lost_won", category="conversion")

    assert endgame.endgame_type == "rook"
    assert endgame.tags == frozenset({"failed_conversion", "failed_to_hold"})
    assert time_focus.tags == frozenset({"time_trouble"})
    assert conversion.tags == frozenset({"lost_won_position", "failed_conversion"})


def test_scenario_matching_keeps_categories_separate():
    opening = focus_from_key("opening:B12:black")
    endgame = focus_from_key("endgame:rook")
    tactic = focus_from_key("tag:missed_fork")

    assert matches_scenario("opening_repair", ["opening_deviation", "B12"], opening)
    assert not matches_scenario("blunder_fix", ["fork"], opening)
    assert matches_scenario("endgame_drill", ["failed_conversion", "rook"], endgame)
    assert not matches_scenario("endgame_drill", ["failed_conversion", "queen"], endgame)
    assert matches_scenario("recurring_motif", ["fork"], tactic)
    assert not matches_scenario("blunder_fix", ["pin"], tactic)


def test_time_and_conversion_scenarios_match_their_tags():
    time_focus = focus_from_key("time:trouble")
    conversion = focus_from_key("conversion:lost_won")

    assert matches_scenario("blunder_fix", ["time_trouble"], time_focus)
    assert not matches_scenario("blunder_fix", ["hanging_piece"], time_focus)
    assert matches_scenario("blunder_fix", ["lost_won_position"], conversion)
    assert not matches_scenario("blunder_fix", ["hanging_piece"], conversion)
