"""Deterministic fallbacks used until plans 04/05/06 land.

These are intentionally simple and deterministic. They keep the API contract
usable (and the frontend unblocked) with no LLM key or scenario validator.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import cast

import chess
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.types import (
    AttemptResult,
    CoachExplanation,
    Color,
    Scenario,
    ScenarioGoal,
    ScenarioType,
)
from app.db.models import Game, Move, ScenarioAttempt, SkillScore, User
from app.db.models import Scenario as ScenarioRow
from app.tagging.weakness import compute_profile, load_profile

SRS_INTERVALS_DAYS = [0, 1, 3, 7, 21]

MOTIF_LESSONS = {
    "fork": "Look for forks: one piece can attack two targets at once.",
    "pin": "Watch for pins that freeze a defender.",
    "skewer": "Look for skewers: force a valuable piece to move and win what is behind it.",
    "discovered_attack": "Moving a piece can uncover an attack from a slider behind it.",
    "double_check": "Double check: the king must move, so the follow-up is usually decisive.",
    "back_rank": "Keep an escape square for your king on the back rank.",
    "mate_in_n": "When the king is short of squares, calculate forced mates.",
    "hanging_piece": "Check whether your pieces are defended before every move.",
    "trapped_piece": "A piece with no safe squares is often lost; watch its escape routes.",
    "capture_free_material": "Scan captures first: free material is often available.",
    "hung_piece": "Loose pieces drop off: keep every piece defended.",
    "missed_tactic": "Slow down when the position contains forcing moves.",
    "missed_mate": "Always check forcing moves and mate patterns first.",
    "blundered_mate": "Before moving, check whether the opponent has a forcing mate.",
    "time_trouble": "Manage the clock so you are not rushed in critical positions.",
    "lost_won_position": "When winning, simplify and avoid unnecessary risks.",
    "failed_conversion": "Convert endgames by activating your king and fixing pawn weaknesses.",
    "failed_to_hold": (
        "In worse positions, prioritise activity and counterplay over passive defence."
    ),
    "opening_deviation": "Review your opening lines and the plans behind them.",
}


def profile_summary(session: Session, user: User) -> CoachExplanation:
    items = load_profile(session, user.id, "all") or compute_profile(session, user.id)
    skills = session.scalar(
        select(SkillScore)
        .where(SkillScore.user_id == user.id)
        .order_by(SkillScore.computed_at.desc())
        .limit(1)
    )
    if not items:
        return CoachExplanation(
            headline="Not enough analysed games yet",
            what_happened="Sync and analyse a few more games to build a weakness profile.",
            what_was_better="Aim for at least 20 analysed games so patterns are meaningful.",
            lesson="Consistency beats volume: review a small set carefully.",
            used_fallback=True,
        )
    top = items[0]
    second = items[1] if len(items) > 1 else None
    weakest_skill = None
    if skills:
        weakest_skill = min(skills.dimensions, key=lambda d: float(d.get("score", 100)))
    headline = f"Work on {top.label.lower()}"
    happened = (
        f"Your most costly pattern is {top.label.lower()}; it appears "
        f"{top.occurrences} times in the last {top.sample_size} opportunities."
    )
    better = top.label
    if second is not None:
        better += f" Next, focus on {second.label.lower()}."
    if weakest_skill:
        better += (
            f" Your lowest skill score is {weakest_skill['key'].replace('_', ' ')} "
            f"({float(weakest_skill['score']):.0f}/100)."
        )
    return CoachExplanation(
        headline=headline,
        what_happened=happened,
        what_was_better=better,
        lesson=MOTIF_LESSONS.get(top.key.removeprefix("tag:").removeprefix("missed_"), top.label),
        used_fallback=True,
    )


def move_explanation(session: Session, move: Move) -> CoachExplanation:
    game = session.get(Game, move.game_id)
    tags = [tag.tag for tag in move.tags]
    best_san = _san(move.fen_before, move.best_uci)
    played_san = move.san
    win_before = move.win_before if move.win_before is not None else 50.0
    win_after = move.win_after if move.win_after is not None else win_before
    headline = f"{played_san} was a {move.classification or 'weak'} move"
    happened = (
        f"You played {played_san}. Your winning chances went from "
        f"{win_before:.0f}% to {win_after:.0f}%."
    )
    if best_san:
        better = f"The engine preferred {best_san}"
        if move.best_pv_uci:
            better += f" (line: {' '.join(move.best_pv_uci[:4])})"
        better += "."
    else:
        better = "Review the engine's preferred continuation."
    lesson = "Compare your move with the engine line and identify the first difference."
    for tag in tags:
        if tag in MOTIF_LESSONS:
            lesson = MOTIF_LESSONS[tag]
            break
    if game is not None and move.clock_ms_after is not None and "time_trouble" in tags:
        lesson = MOTIF_LESSONS["time_trouble"]
    return CoachExplanation(
        headline=headline,
        what_happened=happened,
        what_was_better=better,
        lesson=lesson,
        drill_tag=tags[0] if tags else None,
        used_fallback=True,
    )


def evaluate_attempt(
    session: Session,
    scenario: ScenarioRow,
    moves_uci: list[str],
    *,
    time_ms: int | None,
    reveal: bool,
) -> AttemptResult:
    accepted = set(scenario.accepted_moves)
    first = moves_uci[0] if moves_uci else None
    correct = bool(first and first in accepted)
    previous_box = _previous_box(session, scenario)
    box = min(5, previous_box + 1) if correct else 1
    due_at = datetime.now(UTC) + timedelta(days=SRS_INTERVALS_DAYS[box - 1])
    solution = list(scenario.solution_pv_uci)
    done = True
    feedback = (
        "Correct: that is one of the engine's top moves."
        if correct
        else ("Not best: this move gives up the advantage. Try again.")
    )
    next_move = solution[1] if correct and len(solution) > 1 else None
    return AttemptResult(
        correct=correct,
        accepted=bool(first),
        feedback=feedback,
        next_opponent_move=next_move,
        done=done,
        solution_pv=solution if (reveal or (correct and done)) else None,
        box=box,
        due_at=due_at.isoformat(),
    )


def persist_attempt(
    session: Session,
    scenario: ScenarioRow,
    moves_uci: list[str],
    time_ms: int | None,
    result: AttemptResult,
) -> None:
    session.add(
        ScenarioAttempt(
            scenario_id=scenario.id,
            user_id=scenario.user_id,
            moves_uci=moves_uci,
            correct=result.correct,
            time_ms=time_ms,
            box=result.box or 1,
            due_at=datetime.fromisoformat(result.due_at) if result.due_at else None,
        )
    )
    session.flush()


def public_scenario(row: ScenarioRow) -> dict[str, object]:
    source = getattr(row, "source_game", None)
    return {
        "id": row.id,
        "fen": row.fen,
        "side_to_move": row.side_to_move,
        "user_color": source.user_color if source is not None else row.side_to_move,
        "scenario_type": row.scenario_type,
        "goal": row.goal,
        "theme_tags": list(row.theme_tags),
        "difficulty": row.difficulty,
        "hint_levels": len(row.hint or {}),
        "source_game_id": row.source_game_id,
        "source_ply": row.source_ply,
    }


def scenario_core(row: ScenarioRow) -> Scenario:
    return Scenario(
        id=row.id,
        fen=row.fen,
        side_to_move=cast(Color, row.side_to_move),
        scenario_type=cast(ScenarioType, row.scenario_type),
        goal=ScenarioGoal(row.goal),
        accepted_moves=list(row.accepted_moves),
        solution_pv_uci=list(row.solution_pv_uci),
        theme_tags=list(row.theme_tags),
        difficulty=row.difficulty,
        hint=dict(row.hint or {}),
        source_game_id=row.source_game_id,
        source_ply=row.source_ply,
    )


def _previous_box(session: Session, scenario: ScenarioRow) -> int:
    previous = session.scalar(
        select(ScenarioAttempt)
        .where(
            ScenarioAttempt.scenario_id == scenario.id,
            ScenarioAttempt.user_id == scenario.user_id,
        )
        .order_by(ScenarioAttempt.attempted_at.desc(), ScenarioAttempt.id.desc())
        .limit(1)
    )
    return previous.box if previous else 1


def _san(fen: str, uci: str | None) -> str | None:
    if not uci:
        return None
    try:
        board = chess.Board(fen)
        move = chess.Move.from_uci(uci)
        if move not in board.legal_moves:
            return None
        return board.san(move)
    except ValueError:
        return None


def warnings_json(warnings: list[str]) -> str | None:
    return json.dumps(warnings) if warnings else None
