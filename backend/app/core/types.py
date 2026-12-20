"""Shared pydantic contracts (docs/00 §6)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Color = Literal["white", "black"]
Classification = Literal["best", "excellent", "good", "inaccuracy", "mistake", "blunder"]


class EvalScore(BaseModel):
    """Engine score from White's point of view."""

    cp: int
    mate: int | None = None


class EngineLine(BaseModel):
    rank: int
    score: EvalScore
    pv_uci: list[str] = Field(default_factory=list)


class WeaknessItem(BaseModel):
    key: str
    category: Literal["tactic", "opening", "endgame", "time", "conversion"]
    label: str
    occurrences: int
    sample_size: int
    rate: float
    avg_win_loss: float
    severity: float
    example_move_ids: list[int] = Field(default_factory=list)
    low_confidence: bool = False


class MistakeExample(BaseModel):
    """A real analysed mistake that can be reopened at its exact position."""

    move_id: int
    game_id: int
    ply: int
    san: str
    best_san: str | None = None
    classification: Classification | None = None
    win_loss: float | None = None
    phase: str | None = None
    tags: list[str] = Field(default_factory=list)
    weakness_key: str | None = None
    opening_name: str | None = None
    time_class: str | None = None
    end_time: datetime | None = None
    opponent: str | None = None
    result: str | None = None
    game_url: str | None = None
    scenario_id: int | None = None


class SkillDimensionScore(BaseModel):
    key: Literal["tactics", "opening", "endgame", "time_management", "overall_accuracy"]
    score: float
    baseline_score: float | None = None
    delta_vs_baseline: float | None = None
    trend: float | None = None
    sample_size: int
    confidence: Literal["low", "medium", "high"]
    components: dict[str, float] = Field(default_factory=dict)
    baseline_source: str | None = None
    baseline_estimated: bool = False


class ScenarioGoal(StrEnum):
    FIND_BEST_MOVE = "find_best_move"
    WIN_MATERIAL = "win_material"
    FORCE_MATE = "force_mate"
    CONVERT_ADVANTAGE = "convert_advantage"
    HOLD_POSITION = "hold_position"


ScenarioType = Literal[
    "blunder_fix", "missed_tactic", "recurring_motif", "endgame_drill", "opening_repair"
]


class Scenario(BaseModel):
    id: int | None = None
    fen: str
    side_to_move: Color
    scenario_type: ScenarioType
    goal: ScenarioGoal
    accepted_moves: list[str] = Field(default_factory=list)
    solution_pv_uci: list[str] = Field(default_factory=list)
    theme_tags: list[str] = Field(default_factory=list)
    difficulty: int = Field(ge=1, le=5)
    hint: dict[str, str] = Field(default_factory=dict)
    source_game_id: int | None = None
    source_ply: int | None = None


class AttemptResult(BaseModel):
    correct: bool
    accepted: bool
    feedback: str
    next_opponent_move: str | None = None
    done: bool = False
    solution_pv: list[str] | None = None
    box: int | None = None
    due_at: str | None = None


class CoachExplanation(BaseModel):
    headline: str
    what_happened: str
    what_was_better: str
    lesson: str
    drill_tag: str | None = None
    used_fallback: bool = False
    validated: bool = True
    cached: bool = False


class CoachFacts(BaseModel):
    """Base marker; concrete facts live in app.coach.facts."""

    model_config = ConfigDict(extra="allow")


class TagDetail(BaseModel):
    tag: str
    role: Literal["mistake_cause", "missed_opportunity", "context"]
    details: dict[str, Any] = Field(default_factory=dict)


class MoveOut(BaseModel):
    id: int
    ply: int
    color: Color
    san: str
    uci: str
    fen_before: str
    fen_after: str
    clock_ms_after: int | None = None
    time_spent_ms: int | None = None
    eval_after_cp: int | None = None
    eval_after_mate: int | None = None
    win_before: float | None = None
    win_after: float | None = None
    win_loss: float | None = None
    accuracy: float | None = None
    classification: Classification | None = None
    phase: str | None = None
    is_user_move: bool = False
    best_uci: str | None = None
    best_san: str | None = None


class GameSummary(BaseModel):
    id: int
    url: str | None = None
    end_time: str | None = None
    time_class: str | None = None
    time_control: str | None = None
    user_color: Color
    opponent: str | None = None
    user_rating: int | None = None
    opponent_rating: int | None = None
    result: str | None = None
    accuracy_user: float | None = None
    accuracy_opponent: float | None = None
    acpl_user: float | None = None
    acpl_opponent: float | None = None
    blunders_user: int | None = None
    mistakes_user: int | None = None
    inaccuracies_user: int | None = None
    opening_name: str | None = None
    analysis_depth: int | None = None


class GameDetail(GameSummary):
    pgn: str
    moves: list[MoveOut] = Field(default_factory=list)
