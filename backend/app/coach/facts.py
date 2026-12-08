"""Deterministic facts builders for the grounded coach (docs/06 §1).

Everything the LLM is allowed to say must exist in these models. SAN conversion
happens here so the validator can rely on ``allowed_san_tokens``.
"""

from __future__ import annotations

import logging
from typing import Literal, cast

import chess
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.chess_utils import (
    board_from_fen,
    fen_key,
    material_by_color,
    move_number,
    pv_to_san,
)
from app.core.types import EvalScore, SkillDimensionScore, TagDetail, WeaknessItem
from app.core.winprob import win_pct_from_score
from app.db.models import Move, PositionEval, SkillScore
from app.scoring.service import load_scores
from app.tagging.weakness import compute_profile, load_profile

logger = logging.getLogger(__name__)

MAX_LINE_PLIES = 6


class MoveFacts(BaseModel):
    model_config = ConfigDict(frozen=True)

    fen_before: str
    side_to_move: Literal["white", "black"]
    move_number: int
    played_san: str
    best_san: str
    played_classification: str
    eval_before_user_pov_cp: int | None = None
    eval_before_mate: int | None = None
    eval_after_user_pov_cp: int | None = None
    eval_after_mate: int | None = None
    win_pct_before: float
    win_pct_after: float
    win_loss: float
    best_line_san: list[str] = Field(default_factory=list)
    refutation_line_san: list[str] = Field(default_factory=list)
    phase: str = "unknown"
    tags: list[TagDetail] = Field(default_factory=list)
    time_spent_ms: int | None = None
    clock_ms_after: int | None = None
    in_time_trouble: bool = False
    material_balance_before: int = 0
    material_balance_after_best_line: int | None = None
    allowed_san_tokens: list[str] = Field(default_factory=list)


class ExamplePosition(BaseModel):
    model_config = ConfigDict(frozen=True)

    move_id: int
    fen_before: str
    played_san: str
    best_san: str | None = None
    tag: str


class ProfileFacts(BaseModel):
    model_config = ConfigDict(frozen=True)

    top_weaknesses: list[WeaknessItem] = Field(default_factory=list)
    skills: list[SkillDimensionScore] = Field(default_factory=list)
    window_games: int = 0
    example_positions: list[ExamplePosition] = Field(default_factory=list)


def build_move_facts(
    session: Session | None,
    move: Move,
    *,
    refutation_pv: list[str] | None = None,
) -> MoveFacts:
    """Build move facts from stored analysis; never calls the engine."""

    board = board_from_fen(move.fen_before)
    color = chess.WHITE if move.color == "white" else chess.BLACK
    tags = [
        TagDetail(
            tag=tag.tag,
            role=cast(Literal["mistake_cause", "missed_opportunity", "context"], tag.role),
            details=dict(tag.details or {}),
        )
        for tag in move.tags
    ]
    best_san = _san(move.fen_before, move.best_uci) or ""
    best_line = pv_to_san(move.fen_before, list(move.best_pv_uci or [])[:MAX_LINE_PLIES])

    if refutation_pv is None:
        refutation_pv = _refutation_pv(session, move.fen_after)
    refutation = pv_to_san(move.fen_after, refutation_pv[:MAX_LINE_PLIES])

    sign = 1 if color == chess.WHITE else -1
    eval_before_cp = None if move.eval_before_cp is None else sign * move.eval_before_cp
    eval_before_mate = None if move.eval_before_mate is None else sign * move.eval_before_mate
    eval_after_cp = None if move.eval_after_cp is None else sign * move.eval_after_cp
    eval_after_mate = None if move.eval_after_mate is None else sign * move.eval_after_mate

    win_before = move.win_before
    if win_before is None:
        win_before = win_pct_from_score(_score(move.eval_before_cp, move.eval_before_mate), color)
    win_after = move.win_after
    if win_after is None:
        win_after = win_pct_from_score(_score(move.eval_after_cp, move.eval_after_mate), color)
    win_loss = move.win_loss if move.win_loss is not None else max(0.0, win_before - win_after)

    after_board = board.copy()
    for san in best_line:
        try:
            after_board.push_san(san)
        except ValueError:
            break

    allowed = [
        token
        for token in [move.san, best_san, *best_line, *refutation]
        if token and token not in {"—", "-"}
    ]

    return MoveFacts(
        fen_before=move.fen_before,
        side_to_move="white" if color == chess.WHITE else "black",
        move_number=move_number(move.fen_before, move.ply),
        played_san=move.san,
        best_san=best_san,
        played_classification=move.classification or "inaccuracy",
        eval_before_user_pov_cp=eval_before_cp,
        eval_before_mate=eval_before_mate,
        eval_after_user_pov_cp=eval_after_cp,
        eval_after_mate=eval_after_mate,
        win_pct_before=round(win_before, 2),
        win_pct_after=round(win_after, 2),
        win_loss=round(win_loss, 2),
        best_line_san=best_line,
        refutation_line_san=refutation,
        phase=move.phase or "unknown",
        tags=tags,
        time_spent_ms=move.time_spent_ms,
        clock_ms_after=move.clock_ms_after,
        in_time_trouble=any(tag.tag == "time_trouble" for tag in tags),
        material_balance_before=material_by_color(board, color),
        material_balance_after_best_line=material_by_color(after_board, color),
        allowed_san_tokens=sorted(dict.fromkeys(allowed)),
    )


def build_profile_facts(session: Session, user_id: int, scope: str = "all") -> ProfileFacts:
    items = load_profile(session, user_id, scope) or compute_profile(session, user_id, scope)
    skills = load_scores(session, user_id, scope)

    window_games = 0
    row = session.scalar(
        select(SkillScore)
        .where(SkillScore.user_id == user_id, SkillScore.scope_key == scope)
        .order_by(SkillScore.computed_at.desc())
        .limit(1)
    )
    if row is not None:
        window_games = int(row.window_games)
    if window_games == 0 and items:
        window_games = max(item.sample_size for item in items)

    examples: list[ExamplePosition] = []
    move_ids = [mid for item in items[:3] for mid in item.example_move_ids[:3]]
    if move_ids:
        moves = {
            move.id: move
            for move in session.scalars(
                select(Move).where(Move.id.in_(move_ids)).options(selectinload(Move.tags))
            )
        }
        tag_by_move = {mid: _tag_for(items, mid) for mid in move_ids}
        for mid in dict.fromkeys(move_ids):
            move = moves.get(mid)
            if move is None:
                continue
            examples.append(
                ExamplePosition(
                    move_id=move.id,
                    fen_before=move.fen_before,
                    played_san=move.san,
                    best_san=_san(move.fen_before, move.best_uci),
                    tag=tag_by_move.get(mid) or "mistake",
                )
            )
    return ProfileFacts(
        top_weaknesses=items,
        skills=skills,
        window_games=window_games,
        example_positions=examples,
    )


def _refutation_pv(session: Session | None, fen_after: str) -> list[str]:
    if session is None:
        return []
    row = session.scalar(
        select(PositionEval)
        .where(PositionEval.fen_key == fen_key(fen_after))
        .order_by(PositionEval.depth.desc(), PositionEval.id.desc())
        .limit(1)
    )
    if row is None or not row.lines:
        return []
    first = row.lines[0]
    return [str(uci) for uci in first.get("pv_uci", [])]


def _tag_for(items: list[WeaknessItem], move_id: int) -> str | None:
    for item in items:
        if move_id in item.example_move_ids:
            return item.key
    return None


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


def _score(cp: int | None, mate: int | None) -> EvalScore:
    return EvalScore(cp=cp if cp is not None else 0, mate=mate)


__all__ = [
    "ExamplePosition",
    "MoveFacts",
    "ProfileFacts",
    "build_move_facts",
    "build_profile_facts",
]
