"""Generate engine-verified scenarios from real mistakes (docs/05)."""

from __future__ import annotations

import logging
from collections import Counter, defaultdict
from typing import Any

import chess
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.analysis.engine_pool import EnginePool
from app.analysis.eval_cache import EvalCache
from app.core.chess_utils import fen_key
from app.core.config import settings
from app.core.timing import incr, timed
from app.core.types import ScenarioGoal
from app.db.models import Game, Move, MoveTag, Scenario, User
from app.scenarios.focus import (
    Focus,
    focus_for_item,
    focus_from_key,
    focus_tag_names,
    matches_move,
)
from app.scenarios.validator import Draft, validate
from app.tagging.detectors import DETECTORS
from app.tagging.weakness import compute_profile, load_profile

logger = logging.getLogger(__name__)

MAX_PER_GAME = 3
MAX_CANDIDATE_MOVES = 200
MAX_PER_FOCUS = 40
MAX_FOCUSES = 5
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
    focus_key: str | None = None,
    engine: Any | None = None,
    depth: int | None = None,
    cache: Any | None = None,
) -> list[Scenario]:
    """Build, validate and persist up to ``count`` de-duplicated scenarios.

    By default candidate moves are interleaved across the user's top weakness
    categories, so an opening or endgame weakness is not crowded out by a long
    tail of tactical blunders. ``focus_key`` restricts generation to a single
    weakness key such as ``opening:B12:black``.
    """

    user = session.get(User, user_id)
    if user is None or count <= 0:
        return []

    with timed("scenario.load_profile"):
        items = load_profile(session, user_id, "all") or compute_profile(session, user_id)
    focuses = [focus_for_item(item) for item in items[:MAX_FOCUSES]]
    focus = focus_from_key(focus_key) if focus_key else None
    top_motifs = [next(iter(item.motifs)) for item in focuses if item.category == "tactic"][:5]

    with timed("scenario.candidate_moves"):
        moves = _candidate_moves(session, user_id, focus_tags, focuses, focus)
    if not moves:
        return []
    incr("scenario.candidates", len(moves))
    with timed("scenario.rank_moves"):
        moves = _rank_moves(moves, [focus] if focus is not None else focuses)

    with timed("scenario.drafts"):
        drafts = _drafts(moves, top_motifs)
    if not drafts:
        return []
    incr("scenario.drafts", len(drafts))

    cfg = settings.analysis
    validation_depth = depth or cfg.depth + cfg.scenario_validation_extra_depth
    own_engine = cache is None and engine is None
    pool: EnginePool | None = None
    with timed("scenario.engine_init"):
        if cache is None:
            pool = engine if engine is not None else EnginePool()
            cache = EvalCache(session, pool, depth=validation_depth, multipv=3, label="scenario")

    with timed("scenario.load_existing"):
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
                incr("scenario.duplicates")
                continue
            if draft.source_game_id is not None and per_game[draft.source_game_id] >= MAX_PER_GAME:
                incr("scenario.per_game_cap")
                continue
            with timed("scenario.validate"):
                validated = validate(draft, cache=cache, depth=validation_depth)
            incr("scenario.validations")
            if validated is None:
                incr("scenario.rejected")
                continue
            with timed("scenario.persist"):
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
            incr("scenario.created")
            created.append(row)
            existing.add(key)
            if draft.source_game_id is not None:
                per_game[draft.source_game_id] += 1
        return created
    finally:
        if own_engine and pool is not None:
            with timed("scenario.engine_close"):
                pool.close()


def _candidate_moves(
    session: Session,
    user_id: int,
    focus_tags: list[str] | None,
    focuses: list[Focus],
    focus: Focus | None,
) -> list[Move]:
    if focus is not None:
        return [
            move
            for move in _load_moves(session, user_id, focus_tag_names(focus))
            if matches_move(move, focus)
        ]

    if focus_tags:
        wanted = {_motif(tag) for tag in focus_tags} | set(focus_tags)
        moves = _load_moves(session, user_id, frozenset(wanted))
        return [
            move
            for move in moves
            if wanted & {tag.tag for tag in move.tags}
            or wanted & {_motif(t.tag) for t in move.tags}
        ]

    by_id = {move.id: move for move in _load_moves(session, user_id, None)}
    for weak_focus in focuses:
        for move in _load_moves(session, user_id, focus_tag_names(weak_focus), limit=MAX_PER_FOCUS):
            if matches_move(move, weak_focus):
                by_id.setdefault(move.id, move)
    return list(by_id.values())


def _load_moves(
    session: Session,
    user_id: int,
    tag_names: frozenset[str] | None,
    *,
    limit: int = MAX_CANDIDATE_MOVES,
) -> list[Move]:
    stmt = (
        select(Move)
        .join(Game, Move.game_id == Game.id)
        .where(Game.user_id == user_id, Move.is_user_move.is_(True))
        .options(
            selectinload(Move.tags),
            selectinload(Move.game).selectinload(Game.stats),
        )
        .order_by(Move.win_loss.desc().nulls_last(), Move.id)
        .limit(limit)
    )
    if tag_names:
        stmt = stmt.where(Move.tags.any(MoveTag.tag.in_(sorted(tag_names))))
    return list(session.scalars(stmt))


def _rank_moves(moves: list[Move], focuses: list[Focus]) -> list[Move]:
    """Round-robin candidates across weakness ranks, then by win% lost."""

    if not focuses:
        return sorted(moves, key=_move_order)

    groups: dict[int, list[Move]] = defaultdict(list)
    for move in moves:
        rank = next(
            (index for index, focus in enumerate(focuses) if matches_move(move, focus)),
            len(focuses),
        )
        groups[rank].append(move)
    for group in groups.values():
        group.sort(key=_move_order)

    ordered: list[Move] = []
    while any(groups.values()):
        for rank in sorted(groups):
            if groups[rank]:
                ordered.append(groups[rank].pop(0))
    return ordered


def _move_order(move: Move) -> tuple[float, int]:
    return (-(move.win_loss or 0.0), move.id)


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
            move,
            board,
            side,
            "endgame_drill",
            ScenarioGoal.CONVERT_ADVANTAGE,
            _situation_theme("failed_conversion", tags, _endgame_type(move)),
            rating,
        )
    if "failed_to_hold" in tags:
        return _draft(
            move,
            board,
            side,
            "endgame_drill",
            ScenarioGoal.HOLD_POSITION,
            _situation_theme("failed_to_hold", tags, _endgame_type(move)),
            rating,
        )
    if "opening_deviation" in tags:
        context = _opening_context(move)
        return _draft(
            move,
            board,
            side,
            "opening_repair",
            ScenarioGoal.FIND_BEST_MOVE,
            _situation_theme("opening_deviation", tags, context.get("eco", "")),
            rating,
            context=context,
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
    *,
    context: dict[str, str] | None = None,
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
        context=context,
    )


def _theme_tags(move: Move, tags: set[str]) -> tuple[str, ...]:
    motifs = sorted(tag for tag in tags if tag in DETECTORS)
    situations = sorted(tag for tag in tags if tag in SITUATION_TAGS)
    ordered = motifs + situations
    if not ordered:
        ordered = [move.classification or "tactic"]
    return tuple(ordered[:3])


def _situation_theme(situation: str, tags: set[str], *extra: str) -> tuple[str, ...]:
    """Keep the defining situation first so hints and filters stay on-topic."""

    motifs = sorted(tag for tag in tags if tag in DETECTORS)
    return _with_extra((situation,), *extra, *motifs)


def _with_extra(theme: tuple[str, ...], *extra: str) -> tuple[str, ...]:
    values = [tag for tag in (*theme, *extra) if tag]
    return tuple(dict.fromkeys(values))[:4]


def _opening_context(move: Move) -> dict[str, str]:
    tag = next((tag for tag in move.tags if tag.tag == "opening_deviation"), None)
    details = tag.details if tag is not None else {}
    game = move.game
    eco = str(details.get("eco") or (game.eco if game is not None else "") or "").upper()
    name = str(details.get("opening") or (game.opening_name if game is not None else "") or "")
    return {key: value for key, value in {"eco": eco, "opening": name}.items() if value}


def _endgame_type(move: Move) -> str:
    game = move.game
    stats = game.stats if game is not None else None
    return stats.endgame_type if stats is not None and stats.endgame_type else ""


def _rating(move: Move) -> int | None:
    game = move.game
    if game is None:
        return None
    return game.white_rating if game.user_color == "white" else game.black_rating


def _motif(key: str) -> str:
    return key.split(":")[-1].removeprefix("missed_").removeprefix("allowed_")


__all__ = ["generate"]
