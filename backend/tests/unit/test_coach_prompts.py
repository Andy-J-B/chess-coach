from __future__ import annotations

from pathlib import Path

from app.coach.facts import ExamplePosition, MoveFacts, ProfileFacts
from app.coach.prompts import build_move_prompt
from app.coach.templates import move_template, profile_template
from app.core.types import TagDetail, WeaknessItem

FIXTURE = Path(__file__).parents[1] / "fixtures" / "coach_move_prompt.txt"


def snapshot_facts() -> MoveFacts:
    return MoveFacts(
        fen_before="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        side_to_move="white",
        move_number=1,
        played_san="e4",
        best_san="d4",
        played_classification="blunder",
        eval_before_user_pov_cp=20,
        eval_after_user_pov_cp=-250,
        win_pct_before=55.0,
        win_pct_after=35.0,
        win_loss=20.0,
        best_line_san=["d4", "d5"],
        refutation_line_san=["e5"],
        phase="opening",
        tags=[TagDetail(tag="fork", role="mistake_cause", details={})],
        time_spent_ms=4000,
        clock_ms_after=176_000,
        material_balance_before=0,
        material_balance_after_best_line=0,
        allowed_san_tokens=["e4", "d4", "d5", "e5"],
    )


def test_move_prompt_snapshot_is_stable():
    system, user = build_move_prompt(snapshot_facts())
    expected = FIXTURE.read_text(encoding="utf-8")
    assert expected == f"{system}\n--- user ---\n{user}\n"


def test_move_template_mentions_facts_and_does_not_invent():
    text = move_template(snapshot_facts())
    assert text.headline == "e4 was a blunder"
    assert "55%" in text.what_happened
    assert "35%" in text.what_happened
    assert "d4" in text.what_was_better
    assert text.drill_tag == "fork"


def test_move_template_without_tags_uses_generic_lesson():
    facts = snapshot_facts().model_copy(update={"tags": []})
    text = move_template(facts)
    assert text.drill_tag is None
    assert "Compare your move" in text.lesson


def test_move_template_mentions_time_trouble():
    facts = snapshot_facts().model_copy(update={"in_time_trouble": True})
    assert "time trouble" in move_template(facts).what_happened


def test_profile_template_builds_at_most_three_priorities():
    items = [
        WeaknessItem(
            key=f"tag:missed_{name}",
            category="tactic",
            label=name.title(),
            occurrences=4,
            sample_size=40,
            rate=0.1,
            avg_win_loss=10.0,
            severity=1.0,
            example_move_ids=[],
        )
        for name in ["fork", "pin", "skewer", "mate"]
    ]
    facts = ProfileFacts(
        top_weaknesses=items,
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
    text = profile_template(facts)
    assert len(text.priorities) == 3
    assert text.priorities[0].title == "Fork"
    assert "20 games" in text.summary


def test_profile_template_without_data_asks_for_more_games():
    text = profile_template(ProfileFacts())
    assert len(text.priorities) == 1
    assert "not enough" in text.summary.lower()
