"""Deterministic template fallbacks for the coach (docs/06 §5)."""

from __future__ import annotations

from app.coach.facts import MoveFacts, ProfileFacts
from app.coach.validator import CoachText, Priority, ProfileText

MOTIF_LESSONS = {
    "fork": "Look for forks: one piece can attack two targets at once.",
    "pin": "Pins freeze defenders; look for pieces that cannot move without loss.",
    "skewer": "Skewers force a valuable piece to move and win what is behind it.",
    "discovered_attack": "A discovered attack uses a piece behind your moving piece.",
    "double_check": "A double check forces the king to move; calculate the follow-up.",
    "back_rank": "Check the back rank: the king may have no escape square.",
    "mate_in_n": "Check forcing moves first; a forced mate may be available.",
    "hanging_piece": "Loose pieces drop off: keep every piece defended.",
    "trapped_piece": "A piece with no safe squares is often lost.",
    "missed_tactic": "Slow down when the position contains forcing moves.",
    "missed_mate": "Always check forcing moves and mate patterns first.",
    "blundered_mate": "Before moving, check whether the opponent has a forcing mate.",
    "time_trouble": "Manage the clock so you are not rushed in critical positions.",
    "opening_deviation": "Review your opening lines and the plans behind them.",
    "failed_conversion": "Convert endgames by activating your king and fixing pawn weaknesses.",
    "failed_to_hold": (
        "In worse positions, prioritise activity and counterplay over passive defence."
    ),
}

GENERIC_LESSON = "Compare your move with the engine line and identify the first difference."


def move_template(facts: MoveFacts) -> CoachText:
    before = facts.win_pct_before
    after = facts.win_pct_after
    if facts.win_loss >= 1.0:
        happened = (
            f"{facts.played_san} dropped your winning chances from {before:.0f}% to {after:.0f}%."
        )
    else:
        happened = f"{facts.played_san} kept your winning chances near {before:.0f}%."
    if facts.in_time_trouble:
        happened += " You were already in time trouble."

    if facts.best_san:
        better = f"The engine preferred {facts.best_san}"
        if facts.best_line_san:
            better += f" (line: {' '.join(facts.best_line_san[:3])})"
        better += "."
        if facts.refutation_line_san:
            better += (
                f" After your move the reply line starts {' '.join(facts.refutation_line_san[:2])}."
            )
    else:
        better = "Review the engine's preferred continuation."

    return CoachText(
        headline=f"{facts.played_san} was a {facts.played_classification}",
        what_happened=happened,
        what_was_better=better,
        lesson=_lesson(facts),
        drill_tag=facts.tags[0].tag if facts.tags else None,
    )


def profile_template(facts: ProfileFacts) -> ProfileText:
    items = facts.top_weaknesses
    if not items:
        return ProfileText(
            summary=(
                "There are not enough analysed games to identify a clear pattern yet. "
                "Sync and analyse a few more games first."
            ),
            priorities=[
                Priority(
                    title="Build a larger sample",
                    why="Weakness frequencies need more games before they are meaningful.",
                    practice="Aim for at least 20 analysed games, then review this profile again.",
                )
            ],
        )

    top = items[0]
    summary = (
        f"Your most costly pattern is {top.label.lower()}, appearing "
        f"{top.occurrences} times in the last {top.sample_size} opportunities."
    )
    if len(items) > 1:
        summary += f" Next comes {items[1].label.lower()}."
    if facts.window_games:
        summary += f" This summary uses the last {facts.window_games} games."

    priorities = [
        Priority(
            title=item.label,
            why=(
                f"It appears {item.occurrences} times in {item.sample_size} "
                f"opportunities and costs about {item.avg_win_loss:.0f} win% on average."
            ),
            practice=_lesson_for_key(item.key),
        )
        for item in items[:3]
    ]
    return ProfileText(summary=summary, priorities=priorities)


def _lesson(facts: MoveFacts) -> str:
    for tag in facts.tags:
        if tag.tag in MOTIF_LESSONS:
            return MOTIF_LESSONS[tag.tag]
    return GENERIC_LESSON


def _lesson_for_key(key: str) -> str:
    motif = key.split(":")[-1].removeprefix("missed_").removeprefix("allowed_")
    return MOTIF_LESSONS.get(motif, GENERIC_LESSON)


__all__ = ["GENERIC_LESSON", "MOTIF_LESSONS", "move_template", "profile_template"]
