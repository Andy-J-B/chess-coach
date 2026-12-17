"""Ranked weakness profiles with minimum-evidence rules (docs/03 Part C)."""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.timing import incr
from app.core.types import WeaknessItem
from app.db.models import Game, GameStats, Move, WeaknessProfile
from app.tagging.detectors import DETECTORS

logger = logging.getLogger(__name__)

MOTIFS = set(DETECTORS)


def compute_profile(
    session: Session, user_id: int, scope: str = "all", window_games: int = 100
) -> list[WeaknessItem]:
    games = _window_games(session, user_id, scope, window_games)
    if not games:
        return []
    game_ids = [game.id for game in games]
    moves = list(
        session.scalars(
            select(Move)
            .where(Move.game_id.in_(game_ids))
            .options(selectinload(Move.tags))
            .order_by(Move.game_id, Move.ply)
        )
    )
    user_moves = [move for move in moves if move.is_user_move]
    stats_by_game = {
        stat.game_id: stat
        for stat in session.scalars(select(GameStats).where(GameStats.game_id.in_(game_ids)))
    }

    items: list[WeaknessItem] = []
    items.extend(_tactic_items(user_moves, len(user_moves)))
    items.extend(_opening_items(games, moves, stats_by_game))
    items.extend(_endgame_items(games, moves, stats_by_game))
    items.extend(_time_items(games, moves, stats_by_game))
    items.extend(_conversion_items(games, moves))

    cfg = settings.analysis
    filtered: list[WeaknessItem] = []
    for item in items:
        if item.occurrences <= 0 or item.sample_size <= 0:
            continue
        if item.occurrences < cfg.weakness_min_occurrences:
            item.low_confidence = True
        filtered.append(item)
    filtered.sort(key=lambda item: (-item.severity, -item.occurrences))
    return filtered[: cfg.weakness_top_n]


def run(session: Session, user_id: int, game_ids: list[int]) -> None:
    """Recompute and persist profiles for every scope that has games."""

    scopes = ["all"]
    if game_ids:
        classes = set(
            session.scalars(
                select(Game.time_class).where(Game.id.in_(game_ids), Game.time_class.is_not(None))
            )
        )
        scopes.extend(sorted(c for c in classes if c in {"bullet", "blitz", "rapid", "daily"}))
    for scope in dict.fromkeys(scopes):
        recompute_and_persist(session, user_id, scope=scope, window_games=100)
        incr("weakness.scopes")


def persist_profile(
    session: Session, user_id: int, scope: str, items: list[WeaknessItem], window_games: int
) -> None:
    session.execute(
        delete(WeaknessProfile).where(
            WeaknessProfile.user_id == user_id, WeaknessProfile.scope_key == scope
        )
    )
    session.add(
        WeaknessProfile(
            user_id=user_id,
            scope_key=scope,
            computed_at=datetime.now(UTC),
            window_games=window_games,
            items=[item.model_dump() for item in items],
        )
    )
    session.flush()


def load_profile(session: Session, user_id: int, scope: str = "all") -> list[WeaknessItem]:
    row = session.scalar(
        select(WeaknessProfile)
        .where(WeaknessProfile.user_id == user_id, WeaknessProfile.scope_key == scope)
        .order_by(WeaknessProfile.computed_at.desc())
        .limit(1)
    )
    return [WeaknessItem.model_validate(item) for item in row.items] if row else []


def _window_games(session: Session, user_id: int, scope: str, window_games: int) -> list[Game]:
    stmt = select(Game).where(Game.user_id == user_id)
    if scope != "all":
        stmt = stmt.where(Game.time_class == scope)
    stmt = stmt.order_by(Game.end_time.desc().nulls_last()).limit(window_games)
    return list(session.scalars(stmt))


def _tactic_items(user_moves: list[Move], sample_size: int) -> list[WeaknessItem]:
    occurrences: dict[str, list[Move]] = defaultdict(list)
    for move in user_moves:
        for tag in move.tags:
            if tag.role == "missed_opportunity" and tag.tag in MOTIFS:
                occurrences[f"tag:missed_{tag.tag}"].append(move)
            elif tag.role == "mistake_cause" and tag.tag in MOTIFS:
                occurrences[f"tag:allowed_{tag.tag}"].append(move)
            elif tag.tag == "hung_piece":
                occurrences["tag:hung_piece"].append(move)
    items: list[WeaknessItem] = []
    for key, moves in occurrences.items():
        unique = {m.id: m for m in moves}
        wins = [m.win_loss for m in moves if m.win_loss is not None]
        avg = sum(wins) / len(wins) if wins else 0.0
        rate = len(unique) / sample_size if sample_size else 0.0
        label = _tactic_label(key, rate)
        worst = sorted(unique.values(), key=lambda m: -(m.win_loss or 0.0))
        items.append(
            WeaknessItem(
                key=key,
                category="tactic",
                label=label,
                occurrences=len(unique),
                sample_size=sample_size,
                rate=rate,
                avg_win_loss=round(avg, 2),
                severity=rate * avg,
                example_move_ids=[m.id for m in worst][:10],
            )
        )
    return items


def _tactic_label(key: str, rate: float) -> str:
    per100 = rate * 100
    if key.startswith("tag:missed_"):
        return (
            f"Missed {key.removeprefix('tag:missed_').replace('_', ' ')}s "
            f"({per100:.0f} per 100 moves)"
        )
    if key.startswith("tag:allowed_"):
        return (
            f"Allowed {key.removeprefix('tag:allowed_').replace('_', ' ')}s "
            f"({per100:.0f} per 100 moves)"
        )
    if key == "tag:hung_piece":
        return f"Left pieces hanging ({per100:.0f} per 100 moves)"
    return f"{key} ({per100:.0f} per 100 moves)"


def _opening_items(
    games: list[Game], moves: list[Move], stats: dict[int, GameStats]
) -> list[WeaknessItem]:
    deviations: dict[int, Move] = {}
    for move in moves:
        if move.is_user_move and any(t.tag == "opening_deviation" for t in move.tags):
            deviations.setdefault(move.game_id, move)
    groups: dict[tuple[str, str], list[Game]] = defaultdict(list)
    for game in games:
        if game.eco:
            groups[(game.eco, game.user_color)].append(game)
    items: list[WeaknessItem] = []
    for (eco, color), group in groups.items():
        if len(group) < 3:
            continue
        bad = []
        for game in group:
            stat = stats.get(game.id)
            if game.id in deviations or (
                stat
                and stat.opening_eval_ply20_user_pov is not None
                and stat.opening_eval_ply20_user_pov < -50
            ):
                bad.append(game)
        if not bad:
            continue
        wins: list[float] = []
        for g in bad:
            dev = deviations.get(g.id)
            if dev is not None and dev.win_loss is not None:
                wins.append(dev.win_loss)
        avg = sum(wins) / len(wins) if wins else 5.0
        rate = len(bad) / len(group)
        items.append(
            WeaknessItem(
                key=f"opening:{eco}:{color}",
                category="opening",
                label=f"{eco} as {color}: {len(bad)}/{len(group)} games leave theory",
                occurrences=len(bad),
                sample_size=len(group),
                rate=rate,
                avg_win_loss=round(avg, 2),
                severity=rate * avg,
                example_move_ids=[deviations[g.id].id for g in bad if g.id in deviations][:10],
            )
        )
    return items


def _endgame_items(
    games: list[Game], moves: list[Move], stats: dict[int, GameStats]
) -> list[WeaknessItem]:
    failed_tags = {"failed_conversion", "failed_to_hold"}
    bad_games: dict[int, Move] = {}
    for move in moves:
        if move.is_user_move and any(t.tag in failed_tags for t in move.tags):
            bad_games.setdefault(move.game_id, move)
    groups: dict[str, list[Game]] = defaultdict(list)
    for game in games:
        stat = stats.get(game.id)
        if stat and stat.endgame_type:
            groups[stat.endgame_type].append(game)
    items: list[WeaknessItem] = []
    for endgame, group in groups.items():
        bad = [g for g in group if g.id in bad_games]
        if not bad:
            continue
        wins: list[float] = []
        for g in bad:
            move = bad_games[g.id]
            if move.win_loss is not None:
                wins.append(move.win_loss)
        avg = sum(wins) / len(wins) if wins else 10.0
        rate = len(bad) / len(group)
        items.append(
            WeaknessItem(
                key=f"endgame:{endgame}",
                category="endgame",
                label=(
                    f"{endgame.replace('_', ' ').title()} endings: {len(bad)}/{len(group)} failed"
                ),
                occurrences=len(bad),
                sample_size=len(group),
                rate=rate,
                avg_win_loss=round(avg, 2),
                severity=rate * avg,
                example_move_ids=[bad_games[g.id].id for g in bad][:10],
            )
        )
    return items


def _time_items(
    games: list[Game], moves: list[Move], stats: dict[int, GameStats]
) -> list[WeaknessItem]:
    entered = [
        game
        for game in games
        if stats.get(game.id) and stats[game.id].time_trouble_entered_ply is not None
    ]
    if not entered:
        return []
    trouble_moves = [
        move
        for move in moves
        if move.is_user_move and any(t.tag == "time_trouble" for t in move.tags)
    ]
    wins = [m.win_loss for m in trouble_moves if m.win_loss is not None]
    avg = sum(wins) / len(wins) if wins else 0.0
    rate = len(entered) / len(games)
    return [
        WeaknessItem(
            key="time:trouble",
            category="time",
            label=f"Enters time trouble in {len(entered)}/{len(games)} games",
            occurrences=len(entered),
            sample_size=len(games),
            rate=rate,
            avg_win_loss=round(avg, 2),
            severity=rate * avg,
            example_move_ids=[m.id for m in trouble_moves][:10],
        )
    ]


def _conversion_items(games: list[Game], moves: list[Move]) -> list[WeaknessItem]:
    lost: dict[int, Move] = {}
    for move in moves:
        if move.is_user_move and any(t.tag == "lost_won_position" for t in move.tags):
            lost.setdefault(move.game_id, move)
    if not lost:
        return []
    wins = [m.win_loss for m in lost.values() if m.win_loss is not None]
    avg = sum(wins) / len(wins) if wins else 20.0
    rate = len(lost) / len(games)
    return [
        WeaknessItem(
            key="conversion:lost_won",
            category="conversion",
            label=f"Lost won positions in {len(lost)}/{len(games)} games",
            occurrences=len(lost),
            sample_size=len(games),
            rate=rate,
            avg_win_loss=round(avg, 2),
            severity=rate * avg,
            example_move_ids=[m.id for m in lost.values()][:10],
        )
    ]


def recompute_and_persist(
    session: Session, user_id: int, scope: str = "all", window_games: int = 100
) -> list[WeaknessItem]:
    items = compute_profile(session, user_id, scope, window_games)
    persist_profile(session, user_id, scope, items, window_games)
    return items
