"""Generate engine-verified scenarios from real mistakes (docs/05)."""

from __future__ import annotations

import logging
from collections import Counter
from typing import Any

import chess
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.analysis.engine_pool import EnginePool
from app.analysis.eval_cache import EvalCache
from app.core.chess_utils import fen_key
from app.core.config import settings
from app.core.types import ScenarioGoal
from app.db.models import Game, Move, Scenario, User
from app.scenarios.validator import Draft, validate
from app.tagging.detectors import DETECTORS
from app.tagging.weakness import compute_profile, load_profile

logger = logging.getLogger(__name__)

MAX_PER_GAME = 3
MAX_CANDIDATE_MOVES = 200
SITUATION_TAGS = {
    "missed_mate",
    "blundered_mate",
    "opening_deviation",
    "failed_conversion",
    "failed_to_hold",
    "lost_won_position",
}
GENERIC_TAGS = {"missed_tactic", "allowed_tactic", "hung_piece"}


def generate(
    session: Session,
    user_id: int,
    count: int = 20,
    focus_tags: list[str] | None = None,
    *,
    engine: Any | None = None,
    depth: int | None = None,
    cache: Any | None = None,
) -> list[Scenario]:
    """Build, validate and persist up to ``count`` de-duplicated scenarios."""

    user = session.get(User, user_id)
    if user is None or count <= 0:
        return []

    items = load_profile(session, user_id, "all") or compute_profile(session, user_id)
    top_motifs = [
        _motif(item.key)
        for item in items
        if item.category == "tactic" and item.key.startswith("tag:")
    ][:5]

    moves = _candidate_moves(session, user_id, focus_tags)
    if not moves:
        return []
    moves.sort(key=lambda move: _priority(move, top_motifs))

    drafts = _drafts(moves, top_motifs)
    if not drafts:
        return []

    cfg = settings.analysis
    validation_depth = depth or cfg.depth + cfg.scenario_validation_extra_depth
    own_engine = cache is None and engine is None
    pool: EnginePool | None = None
    if cache is None:
        pool = engine if engine is not None else EnginePool()
        cache = EvalCache(session, pool, depth=validation_depth, multipv=3)

    existing = {
        (row.fen_key, row.scenario_type)
        for row in session.scalars(select(Scenario).where(Scenario.user_id == user_id))
    }
    per_game = Counter(
        row.source_game_id
        for row in session.scalars(select(Scenario).where(Scenario.user_id == user_id))
        if row.source_game_id is not None
    )

    created: list[Scenario] = []
    try:
        for draft in drafts:
            if len(created) >= count:
                break
            key = (fen_key(draft.fen), draft.scenario_type)
            if key in existing:
                continue
            if draft.source_game_id is not None and per_game[draft.source_game_id] >= MAX_PER_GAME:
                continue
            validated = validate(draft, cache=cache, depth=validation_depth)
            if validated is None:
                continue
            row = Scenario(
                user_id=user_id,
                fen=draft.fen,
                fen_key=fen_key(draft.fen),
                side_to_move=draft.side_to_move,
                scenario_type=draft.scenario_type,
                goal=draft.goal,
                accepted_moves=validated.accepted_moves,
                solution_pv_uci=validated.solution_pv_uci,
                theme_tags=list(draft.theme_tags),
                difficulty=validated.difficulty,
                source_game_id=draft.source_game_id,
                source_ply=draft.source_ply,
                hint=validated.hint,
            )
            session.add(row)
            session.flush()
            created.append(row)
            existing.add(key)
            if draft.source_game_id is not None:
                per_game[draft.source_game_id] += 1
        return created
    finally:
        if own_engine and pool is not None:
            pool.close()


def _candidate_moves(session: Session, user_id: int, focus_tags: list[str] | None) -> list[Move]:
    stmt = (
        select(Move)
        .join(Game, Move.game_id == Game.id)
        .where(Game.user_id == user_id, Move.is_user_move.is_(True))
        .options(selectinload(Move.tags), selectinload(Move.game))
        .order_by(Move.win_loss.desc().nulls_last(), Move.id)
        .limit(MAX_CANDIDATE_MOVES)
    )
    moves = list(session.scalars(stmt))
    if not focus_tags:
        return moves
    wanted = {_motif(tag) for tag in focus_tags}
    return [
        move
        for move in moves
        if wanted & {tag.tag for tag in move.tags} or wanted & {_motif(t.tag) for t in move.tags}
    ]


def _drafts(moves: list[Move], top_motifs: list[str]) -> list[Draft]:
    drafts: list[Draft] = []
    seen: set[tuple[str, str]] = set()
    for move in moves:
        draft = _draft_for(move, top_motifs)
        if draft is None:
            continue
        key = (fen_key(draft.fen), draft.scenario_type)
        if key in seen:
            continue
        seen.add(key)
        drafts.append(draft)
    return drafts


def _draft_for(move: Move, top_motifs: list[str]) -> Draft | None:
    tags = {tag.tag for tag in move.tags}
    if not tags and move.classification not in {"mistake", "blunder"}:
        return None
    try:
        board = chess.Board(move.fen_before)
    except ValueError:
        return None
    side = "white" if board.turn == chess.WHITE else "black"
    rating = _rating(move)
    theme = _theme_tags(move, tags)

    if "failed_conversion" in tags:
        return _draft(
            move, board, side, "endgame_drill", ScenarioGoal.CONVERT_ADVANTAGE, theme, rating
        )
    if "failed_to_hold" in tags:
        return _draft(move, board, side, "endgame_drill", ScenarioGoal.HOLD_POSITION, theme, rating)
    if "opening_deviation" in tags:
        return _draft(
            move, board, side, "opening_repair", ScenarioGoal.FIND_BEST_MOVE, theme, rating
        )

    missed = "missed_opportunity" in {tag.role for tag in move.tags}
    if missed or "missed_tactic" in tags:
        if "missed_mate" in tags:
            return _draft(
                move, board, side, "missed_tactic", ScenarioGoal.FORCE_MATE, theme, rating
            )
        if top_motifs and tags & set(top_motifs):
            return _draft(
                move, board, side, "recurring_motif", ScenarioGoal.FIND_BEST_MOVE, theme, rating
            )
        return _draft(move, board, side, "missed_tactic", ScenarioGoal.WIN_MATERIAL, theme, rating)

    if move.classification == "blunder" or (
        move.classification == "mistake" and (move.win_loss or 0) >= 15
    ):
        return _draft(move, board, side, "blunder_fix", ScenarioGoal.FIND_BEST_MOVE, theme, rating)
    return None


def _draft(
    move: Move,
    board: chess.Board,
    side: str,
    scenario_type: str,
    goal: ScenarioGoal,
    theme: tuple[str, ...],
    rating: int | None,
) -> Draft:
    return Draft(
        fen=move.fen_before,
        side_to_move=side,
        scenario_type=scenario_type,
        goal=goal.value,
        theme_tags=theme,
        source_game_id=move.game_id,
        source_ply=move.ply,
        played_uci=move.uci,
        played_win_after=move.win_after,
        eval_before_cp=move.eval_before_cp,
        rating=rating,
    )


def _theme_tags(move: Move, tags: set[str]) -> tuple[str, ...]:
    motifs = sorted(tag for tag in tags if tag in DETECTORS)
    situations = sorted(tag for tag in tags if tag in SITUATION_TAGS)
    ordered = motifs + situations
    if not ordered:
        ordered = [move.classification or "tactic"]
    return tuple(ordered[:3])


def _priority(move: Move, top_motifs: list[str]) -> tuple[int, float, int]:
    tags = {tag.tag for tag in move.tags}
    focus = 0 if top_motifs and tags & set(top_motifs) else 1
    return (focus, -(move.win_loss or 0.0), move.id)


def _rating(move: Move) -> int | None:
    game = move.game
    if game is None:
        return None
    return game.white_rating if game.user_color == "white" else game.black_rating


def _motif(key: str) -> str:
    return key.split(":")[-1].removeprefix("missed_").removeprefix("allowed_")


__all__ = ["generate"]
