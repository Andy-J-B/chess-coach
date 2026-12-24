"""API request/response models (docs/07 §B)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.types import (
    AttemptResult,
    Classification,
    CoachExplanation,
    EvalScore,
    MistakeExample,
    ScenarioGoal,
    ScenarioType,
    SkillDimensionScore,
    WeaknessItem,
)
from app.core.types import Color as PlayerColor

Color = str


class SyncRequest(BaseModel):
    max_games: int = Field(default=50, ge=1, le=500)
    months: int = Field(default=3, ge=1, le=24)
    time_classes: list[str] | None = None


class SyncResponse(BaseModel):
    job_id: int


class JobOut(BaseModel):
    id: int
    status: str
    stage: str | None = None
    progress: float
    error: str | None = None
    finished_at: datetime | None = None


class GameSummary(BaseModel):
    id: int
    url: str | None = None
    end_time: datetime | None = None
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


class GameList(BaseModel):
    items: list[GameSummary]
    next_cursor: str | None = None


class TagOut(BaseModel):
    tag: str
    role: str
    details: dict[str, Any] = Field(default_factory=dict)


class MoveOut(BaseModel):
    id: int
    ply: int
    color: Color
    san: str
    uci: str
    fen_before: str
    fen_after: str
    eval: EvalScore | None = None
    win_before: float | None = None
    win_after: float | None = None
    win_loss: float | None = None
    accuracy: float | None = None
    classification: Classification | None = None
    phase: str | None = None
    clock_ms_after: int | None = None
    time_spent_ms: int | None = None
    is_user_move: bool = False
    best_uci: str | None = None
    best_san: str | None = None
    tags: list[TagOut] = Field(default_factory=list)


class GameDetail(GameSummary):
    pgn: str
    moves: list[MoveOut]


class SkillsResponse(BaseModel):
    scope: str
    computed_at: datetime | None = None
    window_games: int | None = None
    dimensions: list[SkillDimensionScore]


class WeaknessesResponse(BaseModel):
    scope: str
    items: list[WeaknessItem]


class MistakesResponse(BaseModel):
    scope: str
    sort: str
    total: int
    items: list[MistakeExample]


class ScenarioPublic(BaseModel):
    id: int
    fen: str
    side_to_move: Color
    """Colour the owning player had in the source game; use this for board orientation."""
    user_color: Color
    scenario_type: ScenarioType
    goal: ScenarioGoal
    theme_tags: list[str]
    difficulty: int
    hint_levels: int
    source_game_id: int | None = None
    source_ply: int | None = None


class ScenarioGenerateRequest(BaseModel):
    count: int = Field(default=20, ge=1, le=100)
    focus_tags: list[str] | None = None
    focus_key: str | None = None


class ScenarioGenerateResponse(BaseModel):
    created: int


class AttemptRequest(BaseModel):
    moves_uci: list[str] = Field(default_factory=list)
    time_ms: int | None = None
    reveal: bool = False


class HintResponse(BaseModel):
    hint: str


class OpponentMoveRequest(BaseModel):
    fen: str = Field(min_length=1)
    target_elo: int = Field(ge=400, le=3000)
    seed: str = Field(min_length=8, max_length=128)


class OpponentMoveResponse(BaseModel):
    uci: str
    san: str
    fen: str
    """Position after the opponent's move."""
    target_elo: int
    policy_version: str


class EngineMoveRequest(BaseModel):
    fen: str = Field(min_length=1)


class EngineMoveResponse(BaseModel):
    uci: str
    san: str
    fen: str
    """Position after Stockfish's move."""
    score: EvalScore
    """White-POV evaluation of Stockfish's chosen line."""
    depth: int


class EngineLineOut(BaseModel):
    rank: int
    uci: str
    san: str
    score: EvalScore
    """White-POV evaluation of this line."""


class PlayedMoveAssessment(BaseModel):
    uci: str
    san: str
    classification: Classification
    played_best: bool
    cp_loss: int
    win_loss: float
    best_uci: str
    best_san: str


class EngineEvaluationRequest(BaseModel):
    fen: str = Field(min_length=1)
    move: str | None = Field(default=None, min_length=1)


class EngineEvaluationResponse(BaseModel):
    fen: str
    side_to_move: Color
    depth: int
    lines: list[EngineLineOut]
    played: PlayedMoveAssessment | None = None


class PlayRating(BaseModel):
    game_id: int
    rating: int
    time_class: str | None = None
    end_time: datetime | None = None


class PlayRatingsResponse(BaseModel):
    latest_rated: PlayRating | None = None
    by_time_class: list[PlayRating]


class HealthResponse(BaseModel):
    status: str
    db: bool
    stockfish: bool


class OpeningSummary(BaseModel):
    id: str
    eco: str
    name: str
    summary: str
    line_count: int
    variations: list[str]


class OpeningList(BaseModel):
    items: list[OpeningSummary]


class OpeningMove(BaseModel):
    uci: str
    san: str


class OpeningState(BaseModel):
    opening_id: str
    opening_name: str
    line_name: str
    player_color: PlayerColor
    fen: str
    side_to_move: PlayerColor
    history_uci: list[str]
    history_san: list[str]
    last_move: OpeningMove | None = None
    status: Literal["your_move", "complete"]


class OpeningStartRequest(BaseModel):
    player_color: PlayerColor
    avoid_uci: str | None = None


class OpeningMoveRequest(BaseModel):
    player_color: PlayerColor
    history_uci: list[str] = Field(default_factory=list)
    move_uci: str = Field(min_length=1)
    avoid_uci: str | None = None


class OpeningMoveResponse(BaseModel):
    accepted: bool
    feedback: str
    state: OpeningState
    attempted_move: OpeningMove | None = None


class OpeningHintRequest(BaseModel):
    player_color: PlayerColor
    history_uci: list[str] = Field(default_factory=list)


class OpeningHintResponse(BaseModel):
    moves: list[OpeningMove]


class ProfileSummaryResponse(BaseModel):
    summary: CoachExplanation


__all__ = [
    "AttemptRequest",
    "AttemptResult",
    "EngineEvaluationRequest",
    "EngineEvaluationResponse",
    "EngineLineOut",
    "EngineMoveRequest",
    "EngineMoveResponse",
    "GameDetail",
    "GameList",
    "GameSummary",
    "HealthResponse",
    "HintResponse",
    "JobOut",
    "MistakesResponse",
    "MoveOut",
    "OpeningHintRequest",
    "OpeningHintResponse",
    "OpeningList",
    "OpeningMove",
    "OpeningMoveRequest",
    "OpeningMoveResponse",
    "OpeningStartRequest",
    "OpeningState",
    "OpeningSummary",
    "PlayedMoveAssessment",
    "ProfileSummaryResponse",
    "ScenarioGenerateRequest",
    "ScenarioGenerateResponse",
    "ScenarioPublic",
    "SkillsResponse",
    "SyncRequest",
    "SyncResponse",
    "TagOut",
    "WeaknessesResponse",
]
