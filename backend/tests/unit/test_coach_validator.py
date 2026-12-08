from __future__ import annotations

import pytest
from app.coach.facts import ExamplePosition, MoveFacts, ProfileFacts
from app.coach.validator import (
    CoachText,
    Priority,
    ProfileText,
    validate_move_text,
    validate_profile_text,
)
from app.core.types import TagDetail, WeaknessItem
from pydantic import ValidationError


def _facts(**overrides) -> MoveFacts:
    values = {
        "fen_before": "start",
        "side_to_move": "white",
        "move_number": 1,
        "played_san": "e4",
        "best_san": "d4",
        "played_classification": "blunder",
        "eval_before_user_pov_cp": 20,
        "eval_after_user_pov_cp": -250,
        "win_pct_before": 55.0,
        "win_pct_after": 35.0,
        "win_loss": 20.0,
        "best_line_san": ["d4", "d5"],
        "refutation_line_san": ["e5"],
        "tags": [TagDetail(tag="fork", role="mistake_cause")],
        "material_balance_before": 0,
        "material_balance_after_best_line": 0,
        "allowed_san_tokens": ["e4", "d4", "d5", "e5"],
    }
    values.update(overrides)
    return MoveFacts(**values)


def _text(**overrides) -> CoachText:
    values = {
        "headline": "e4 was a blunder",
        "what_happened": "e4 dropped your winning chances from 55% to 35%.",
        "what_was_better": "The engine preferred d4, starting the line d4 d5.",
        "lesson": "Scan forcing captures first.",
        "drill_tag": "fork",
    }
    values.update(overrides)
    return CoachText(**values)


def test_valid_move_text_passes():
    assert validate_move_text(_text(), _facts()) == []


def test_percentages_within_tolerance_pass():
    text = _text(what_happened="e4 dropped your winning chances from 54% to 36%.")
    assert validate_move_text(text, _facts()) == []


@pytest.mark.parametrize("move", ["Nf6", "Qh5", "O-O", "exd5", "e8=Q"])
def test_unknown_san_is_rejected(move: str):
    violations = validate_move_text(
        _text(what_was_better=f"The engine preferred {move}."), _facts()
    )
    assert any("unknown SAN" in item for item in violations)


def test_san_check_suffix_is_normalised():
    assert validate_move_text(_text(what_was_better="The engine preferred d4+."), _facts()) == []


@pytest.mark.parametrize("value", ["80%", "10%", "45%", "100%"])
def test_percentage_outside_facts_is_rejected(value: str):
    violations = validate_move_text(
        _text(what_happened=f"e4 dropped your winning chances to {value}."), _facts()
    )
    assert any("percentage" in item for item in violations)


@pytest.mark.parametrize("number", ["300 cp", "1 pawn", "5 pawns", "-4 pawns"])
def test_centipawn_or_pawn_numbers_outside_facts_are_rejected(number: str):
    violations = validate_move_text(_text(lesson=f"You lost about {number}."), _facts())
    assert any("evaluation number" in item for item in violations)


@pytest.mark.parametrize("number", ["20 cp", "-250 cp", "0 pawns"])
def test_matching_evaluation_numbers_pass(number: str):
    assert validate_move_text(_text(lesson=f"Evaluation: {number}."), _facts()) == []


@pytest.mark.parametrize("word", ["pin", "skewer", "back rank", "discovered attack", "checkmate"])
def test_motif_not_in_tags_is_rejected(word: str):
    violations = validate_move_text(_text(lesson=f"Look for a {word} in this position."), _facts())
    assert any("motif" in item for item in violations)


def test_motif_present_in_tags_is_allowed():
    assert validate_move_text(_text(lesson="Look for a fork."), _facts()) == []


def test_mate_is_allowed_when_the_best_line_mates():
    facts = _facts(best_line_san=["d4", "Qh4#"], allowed_san_tokens=["d4", "Qh4"])
    text = _text(
        headline="A mating chance",
        what_happened="Your winning chances fell.",
        what_was_better="The engine preferred d4.",
        lesson="Look for checkmate.",
    )
    assert validate_move_text(text, facts) == []


def test_unknown_drill_tag_is_rejected():
    violations = validate_move_text(_text(drill_tag="skewer"), _facts())
    assert any("drill_tag" in item for item in violations)


def test_schema_rejects_extra_and_missing_fields():
    with pytest.raises(ValidationError):
        CoachText.model_validate_json(
            '{"headline": "x", "what_happened": "y", "what_was_better": "z",'
            ' "lesson": "l", "extra": 1}'
        )
    with pytest.raises(ValidationError):
        CoachText.model_validate_json('{"headline": "x"}')


def _weakness(**overrides) -> WeaknessItem:
    values = {
        "key": "tag:missed_fork",
        "category": "tactic",
        "label": "Missed forks",
        "occurrences": 4,
        "sample_size": 40,
        "rate": 0.1,
        "avg_win_loss": 12.0,
        "severity": 1.2,
        "example_move_ids": [1],
    }
    values.update(overrides)
    return WeaknessItem(**values)


def _profile_facts() -> ProfileFacts:
    return ProfileFacts(
        top_weaknesses=[_weakness()],
        window_games=20,
        example_positions=[
            ExamplePosition(
                move_id=1,
                fen_before="start",
                played_san="Nf3",
                best_san="Nxe5",
                tag="tag:missed_fork",
            )
        ],
    )


def _profile_text(**overrides) -> ProfileText:
    values = {
        "summary": "Your most costly pattern is missed forks.",
        "priorities": [
            Priority(
                title="Missed forks",
                why="It appears 4 times in 40 opportunities.",
                practice="Scan captures before quiet moves.",
            )
        ],
    }
    values.update(overrides)
    return ProfileText(**values)


def test_valid_profile_text_passes():
    assert validate_profile_text(_profile_text(), _profile_facts()) == []


def test_profile_rejects_too_many_priorities():
    priorities = [Priority(title=f"P{i}", why="why", practice="practice") for i in range(4)]
    violations = validate_profile_text(_profile_text(priorities=priorities), _profile_facts())
    assert any("too many priorities" in item for item in violations)


def test_profile_rejects_missing_priorities_when_weaknesses_exist():
    violations = validate_profile_text(_profile_text(priorities=[]), _profile_facts())
    assert any("missing priorities" in item for item in violations)


def test_profile_rejects_empty_summary():
    violations = validate_profile_text(_profile_text(summary="   "), _profile_facts())
    assert any("empty summary" in item for item in violations)


def test_profile_rejects_unknown_san_and_motif():
    violations = validate_profile_text(
        _profile_text(summary="Play Qh5, then look for a skewer."), _profile_facts()
    )
    assert any("unknown SAN" in item for item in violations)
    assert any("motif" in item for item in violations)
