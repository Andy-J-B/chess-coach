"""Ingestion service: archives → games → moves (docs/01 §3)."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from urllib.parse import urlparse

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.chess_utils import fen_key  # noqa: F401
from app.core.timing import incr, timed
from app.db.models import ArchiveCache, Move
from app.db.repositories import get_or_create_user, upsert_game
from app.ingestion.chesscom_client import ChessComClient, ChessComGame
from app.ingestion.pgn_parser import (
    MIN_ANALYZABLE_PLIES,
    ParsedGame,
    SkipGame,
    parse_game,
)

logger = logging.getLogger(__name__)


@dataclass
class IngestResult:
    new_game_ids: list[int] = field(default_factory=list)
    skipped: int = 0
    errors: list[str] = field(default_factory=list)
    games_fetched: int = 0
    months_scanned: int = 0
    not_modified_months: int = 0
    skip_reasons: dict[str, int] = field(default_factory=dict)


async def ingest_recent(
    session: Session,
    username: str,
    max_games: int = 100,
    max_months: int = 6,
    time_classes: list[str] | None = None,
    *,
    client: ChessComClient | None = None,
) -> IngestResult:
    """Fetch recent games, persist new ones, and return the new game ids.

    Idempotent: repeated runs upsert by `chesscom_uuid` and only insert moves for
    games that have none. ETags make unchanged months conditional requests.
    """

    own_client = client is None
    client = client or ChessComClient()
    result = IngestResult()
    try:
        with timed("ingest.list_archives"):
            archives = await client.list_archives(username)
        user = get_or_create_user(session, username)
        session.flush()
        wanted_classes = {c.lower() for c in time_classes} if time_classes else None
        # A month's ETag is only reusable for an unfiltered sync. Filtered syncs
        # would otherwise hide games that were skipped by the filter.
        use_etag = wanted_classes is None

        # Archive URLs are .../games/YYYY/MM, so a reverse sort walks newest →
        # oldest regardless of the order Chess.com returns them in.
        selected = sorted(archives, reverse=True)[:max_months]
        for archive_url in selected:
            if len(result.new_game_ids) >= max_games:
                break
            parsed = _year_month(archive_url)
            if parsed is None:
                continue
            year, month = parsed
            result.months_scanned += 1
            incr("ingest.months_scanned")
            cache = _get_archive_cache(session, user.id, archive_url)
            cached_etag = cache.etag if cache is not None and cache.complete and use_etag else None
            with timed("ingest.fetch_month"):
                month_resp = await client.get_month(username, year, month, etag=cached_etag)
            if month_resp.not_modified:
                result.not_modified_months += 1
                incr("ingest.not_modified_months")
                _store_etag(
                    session,
                    user.id,
                    archive_url,
                    month_resp.etag or (cache.etag if cache else None),
                    complete=True,
                )
                continue

            games = sorted(month_resp.games, key=lambda g: g.end_time or 0, reverse=True)
            complete = True
            for game in games:
                if wanted_classes and (game.time_class or "").lower() not in wanted_classes:
                    continue
                if len(result.new_game_ids) >= max_games:
                    complete = False
                    break
                result.games_fetched += 1
                with timed("ingest.game"):
                    await _ingest_one(session, user.id, username, game, result)
            _store_etag(
                session,
                user.id,
                archive_url,
                month_resp.etag,
                complete=complete and use_etag,
            )
            if not complete:
                break

        user.last_synced_at = datetime.now(UTC)
        session.flush()
        incr("ingest.games_fetched", result.games_fetched)
        incr("ingest.new_games", len(result.new_game_ids))
        incr("ingest.skipped", result.skipped)
        incr("ingest.errors", len(result.errors))
        return result
    finally:
        if own_client:
            await client.aclose()


async def _ingest_one(
    session: Session,
    user_id: int,
    username: str,
    game: ChessComGame,
    result: IngestResult,
) -> None:
    try:
        with timed("ingest.parse_game"):
            parsed = parse_game(game, username)
    except SkipGame as exc:
        result.skipped += 1
        result.skip_reasons[exc.reason] = result.skip_reasons.get(exc.reason, 0) + 1
        return
    except Exception as exc:
        result.errors.append(f"{game.uuid}: {exc}")
        logger.warning("Failed to parse game %s: %s", game.uuid, exc)
        return

    if len(parsed.moves) < MIN_ANALYZABLE_PLIES:
        result.skipped += 1
        result.skip_reasons["too_short"] = result.skip_reasons.get("too_short", 0) + 1
        return

    with timed("ingest.upsert_game"):
        game_row, created = upsert_game(session, user_id, _game_values(parsed))
    with timed("ingest.check_moves"):
        has_moves = session.scalar(
            select(func.count()).select_from(Move).where(Move.game_id == game_row.id)
        )
    if created or not has_moves:
        with timed("ingest.insert_moves"):
            _insert_moves(session, game_row.id, parsed)
    if created:
        result.new_game_ids.append(game_row.id)


def _game_values(parsed: ParsedGame) -> dict[str, object]:
    return {
        "chesscom_uuid": parsed.chesscom_uuid,
        "url": parsed.url,
        "pgn": parsed.pgn,
        "time_control": parsed.time_control,
        "time_class": parsed.time_class,
        "rated": parsed.rated,
        "rules": parsed.rules,
        "end_time": parsed.end_time,
        "user_color": parsed.user_color,
        "white_username": parsed.white_username,
        "black_username": parsed.black_username,
        "white_rating": parsed.white_rating,
        "black_rating": parsed.black_rating,
        "result_white": parsed.result_white,
        "result_black": parsed.result_black,
        "user_result": parsed.user_result,
        "termination": parsed.termination,
        "eco": parsed.eco,
        "opening_name": parsed.opening_name,
        "ingest_status": "ingested",
    }


def _insert_moves(session: Session, game_id: int, parsed: ParsedGame) -> None:
    session.execute(delete(Move).where(Move.game_id == game_id))  # repair path: reinsert cleanly
    session.add_all(
        [
            Move(
                game_id=game_id,
                ply=m.ply,
                color=m.color,
                san=m.san,
                uci=m.uci,
                fen_before=m.fen_before,
                fen_after=m.fen_after,
                clock_ms_after=m.clock_ms_after,
                time_spent_ms=m.time_spent_ms,
                is_user_move=m.color == parsed.user_color,
            )
            for m in parsed.moves
        ]
    )
    session.flush()


def _get_archive_cache(session: Session, user_id: int, url: str) -> ArchiveCache | None:
    return session.scalar(
        select(ArchiveCache).where(ArchiveCache.user_id == user_id, ArchiveCache.archive_url == url)
    )


def _store_etag(
    session: Session,
    user_id: int,
    url: str,
    etag: str | None,
    *,
    complete: bool,
) -> None:
    row = _get_archive_cache(session, user_id, url)
    if row is None:
        row = ArchiveCache(
            user_id=user_id,
            archive_url=url,
            etag=etag,
            complete=complete,
            fetched_at=datetime.now(UTC),
        )
        session.add(row)
    else:
        row.etag = etag or row.etag
        row.complete = complete
        row.fetched_at = datetime.now(UTC)
    session.flush()


def _year_month(archive_url: str) -> tuple[int, int] | None:
    parts = [p for p in urlparse(archive_url).path.split("/") if p]
    if len(parts) < 2:
        return None
    try:
        return int(parts[-2]), int(parts[-1])
    except ValueError:
        return None
