"""SQLAlchemy 2.0 models implementing docs/00 §5 exactly."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chesscom_username: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    games: Mapped[list[Game]] = relationship(back_populates="user")


class Game(TimestampMixin, Base):
    __tablename__ = "games"
    __table_args__ = (Index("ix_games_user_end_time", "user_id", "end_time"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    chesscom_uuid: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    url: Mapped[str | None] = mapped_column(String(512))
    pgn: Mapped[str] = mapped_column(Text, nullable=False)
    time_control: Mapped[str | None] = mapped_column(String(64))
    time_class: Mapped[str | None] = mapped_column(String(32))
    rated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    rules: Mapped[str | None] = mapped_column(String(32))
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_color: Mapped[str] = mapped_column(String(8), nullable=False)
    white_username: Mapped[str | None] = mapped_column(String(128))
    black_username: Mapped[str | None] = mapped_column(String(128))
    white_rating: Mapped[int | None] = mapped_column(Integer)
    black_rating: Mapped[int | None] = mapped_column(Integer)
    result_white: Mapped[str | None] = mapped_column(String(32))
    result_black: Mapped[str | None] = mapped_column(String(32))
    user_result: Mapped[str | None] = mapped_column(String(16))
    termination: Mapped[str | None] = mapped_column(String(64))
    eco: Mapped[str | None] = mapped_column(String(8))
    opening_name: Mapped[str | None] = mapped_column(String(256))
    ingest_status: Mapped[str] = mapped_column(String(32), default="ingested", nullable=False)
    analysis_depth: Mapped[int | None] = mapped_column(Integer)

    user: Mapped[User] = relationship(back_populates="games")
    moves: Mapped[list[Move]] = relationship(
        back_populates="game", cascade="all, delete-orphan", order_by="Move.ply"
    )
    stats: Mapped[GameStats | None] = relationship(back_populates="game", uselist=False)


class Move(Base):
    __tablename__ = "moves"
    __table_args__ = (
        UniqueConstraint("game_id", "ply", name="uq_moves_game_ply"),
        Index("ix_moves_game_ply", "game_id", "ply"),
        Index("ix_moves_user_classification", "is_user_move", "classification"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), nullable=False)
    ply: Mapped[int] = mapped_column(Integer, nullable=False)
    color: Mapped[str] = mapped_column(String(8), nullable=False)
    san: Mapped[str] = mapped_column(String(16), nullable=False)
    uci: Mapped[str] = mapped_column(String(8), nullable=False)
    fen_before: Mapped[str] = mapped_column(String(128), nullable=False)
    fen_after: Mapped[str] = mapped_column(String(128), nullable=False)
    clock_ms_after: Mapped[int | None] = mapped_column(Integer)
    time_spent_ms: Mapped[int | None] = mapped_column(Integer)

    eval_before_cp: Mapped[int | None] = mapped_column(Integer)
    eval_before_mate: Mapped[int | None] = mapped_column(Integer)
    eval_after_cp: Mapped[int | None] = mapped_column(Integer)
    eval_after_mate: Mapped[int | None] = mapped_column(Integer)
    best_uci: Mapped[str | None] = mapped_column(String(8))
    best_pv_uci: Mapped[list[str] | None] = mapped_column(JSONB)
    second_best_cp: Mapped[int | None] = mapped_column(Integer)
    win_before: Mapped[float | None] = mapped_column(Float)
    win_after: Mapped[float | None] = mapped_column(Float)
    win_loss: Mapped[float | None] = mapped_column(Float)
    accuracy: Mapped[float | None] = mapped_column(Float)
    classification: Mapped[str | None] = mapped_column(String(16))
    phase: Mapped[str | None] = mapped_column(String(16))
    is_user_move: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    game: Mapped[Game] = relationship(back_populates="moves")
    tags: Mapped[list[MoveTag]] = relationship(back_populates="move", cascade="all, delete-orphan")


class PositionEval(TimestampMixin, Base):
    __tablename__ = "position_evals"
    __table_args__ = (
        UniqueConstraint(
            "fen_key", "engine_version", "depth", "multipv", name="uq_position_evals_key"
        ),
        Index("ix_position_evals_fen_key", "fen_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fen_key: Mapped[str] = mapped_column(String(128), nullable=False)
    engine_version: Mapped[str] = mapped_column(String(128), nullable=False)
    depth: Mapped[int] = mapped_column(Integer, nullable=False)
    multipv: Mapped[int] = mapped_column(Integer, nullable=False)
    lines: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)


class MoveTag(Base):
    __tablename__ = "move_tags"
    __table_args__ = (
        UniqueConstraint("move_id", "tag", "role", name="uq_move_tags_move_tag_role"),
        Index("ix_move_tags_tag", "tag"),
        Index("ix_move_tags_move_id", "move_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    move_id: Mapped[int] = mapped_column(ForeignKey("moves.id", ondelete="CASCADE"), nullable=False)
    tag: Mapped[str] = mapped_column(String(64), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)

    move: Mapped[Move] = relationship(back_populates="tags")


class GameStats(Base):
    __tablename__ = "game_stats"

    game_id: Mapped[int] = mapped_column(
        ForeignKey("games.id", ondelete="CASCADE"), primary_key=True
    )
    acpl_white: Mapped[float | None] = mapped_column(Float)
    acpl_black: Mapped[float | None] = mapped_column(Float)
    accuracy_white: Mapped[float | None] = mapped_column(Float)
    accuracy_black: Mapped[float | None] = mapped_column(Float)
    blunders_user: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    mistakes_user: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    inaccuracies_user: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    opening_eval_ply20_user_pov: Mapped[int | None] = mapped_column(Integer)
    time_trouble_entered_ply: Mapped[int | None] = mapped_column(Integer)
    final_phase: Mapped[str | None] = mapped_column(String(16))
    endgame_type: Mapped[str | None] = mapped_column(String(32))

    game: Mapped[Game] = relationship(back_populates="stats")


class WeaknessProfile(Base):
    __tablename__ = "weakness_profiles"
    __table_args__ = (Index("ix_weakness_profiles_user_scope", "user_id", "scope_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    scope_key: Mapped[str] = mapped_column(String(32), nullable=False)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    window_games: Mapped[int] = mapped_column(Integer, nullable=False)
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)


class SkillScore(Base):
    __tablename__ = "skill_scores"
    __table_args__ = (Index("ix_skill_scores_user_scope", "user_id", "scope_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    scope_key: Mapped[str] = mapped_column(String(32), nullable=False)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    window_games: Mapped[int] = mapped_column(Integer, nullable=False)
    dimensions: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)


class Scenario(Base):
    __tablename__ = "scenarios"
    __table_args__ = (
        UniqueConstraint("user_id", "fen_key", "scenario_type", name="uq_scenarios_user_fen_type"),
        Index("ix_scenarios_user", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    fen: Mapped[str] = mapped_column(String(128), nullable=False)
    fen_key: Mapped[str] = mapped_column(String(128), nullable=False)
    side_to_move: Mapped[str] = mapped_column(String(8), nullable=False)
    scenario_type: Mapped[str] = mapped_column(String(32), nullable=False)
    goal: Mapped[str] = mapped_column(String(32), nullable=False)
    accepted_moves: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    solution_pv_uci: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    theme_tags: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    difficulty: Mapped[int] = mapped_column(Integer, nullable=False)
    source_game_id: Mapped[int | None] = mapped_column(ForeignKey("games.id", ondelete="SET NULL"))
    source_ply: Mapped[int | None] = mapped_column(Integer)
    hint: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    attempts: Mapped[list[ScenarioAttempt]] = relationship(
        back_populates="scenario", cascade="all, delete-orphan"
    )
    source_game: Mapped[Game | None] = relationship("Game", lazy="joined", viewonly=True)


class ScenarioAttempt(Base):
    __tablename__ = "scenario_attempts"
    __table_args__ = (Index("ix_scenario_attempts_scenario_time", "scenario_id", "attempted_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scenario_id: Mapped[int] = mapped_column(
        ForeignKey("scenarios.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    moves_uci: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    time_ms: Mapped[int | None] = mapped_column(Integer)
    box: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    scenario: Mapped[Scenario] = relationship(back_populates="attempts")


class CoachExplanationRow(Base):
    __tablename__ = "coach_explanations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cache_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    subject_type: Mapped[str] = mapped_column(String(32), nullable=False)
    subject_id: Mapped[int] = mapped_column(Integer, nullable=False)
    facts: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(16), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    text: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    validated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    used_fallback: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ArchiveCache(Base):
    __tablename__ = "archive_cache"
    __table_args__ = (UniqueConstraint("user_id", "archive_url", name="uq_archive_cache_user_url"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    archive_url: Mapped[str] = mapped_column(String(512), nullable=False)
    etag: Mapped[str | None] = mapped_column(String(256))
    complete: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        Index("ix_jobs_status_created", "status", "created_at"),
        Index("ix_jobs_user_kind_status", "user_id", "kind", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="queued", nullable=False)
    progress: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    stage: Mapped[str | None] = mapped_column(String(64))
    error: Mapped[str | None] = mapped_column(Text)
    timings: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_by: Mapped[str | None] = mapped_column(String(64))
