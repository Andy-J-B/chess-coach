import json
from pathlib import Path

import httpx
import pytest
import respx
from app.core.errors import UserNotFound
from app.db.models import ArchiveCache, Game, Move, User
from app.ingestion.chesscom_client import ChessComClient
from app.ingestion.service import ingest_recent
from sqlalchemy import func, select

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "chesscom"
BASE = "https://api.chess.com/pub"
ARCHIVES = json.loads((FIXTURES / "archives.json").read_text())["archives"]
MONTHS = {
    "2026/11": json.loads((FIXTURES / "2026_11.json").read_text()),
    "2026/10": json.loads((FIXTURES / "2026_10.json").read_text()),
    "2026/09": json.loads((FIXTURES / "2026_09.json").read_text()),
}


def _mock_api():
    respx.get(f"{BASE}/player/fixture_user/games/archives").mock(
        return_value=httpx.Response(200, json={"archives": ARCHIVES})
    )
    for ym, payload in MONTHS.items():
        respx.get(f"{BASE}/player/fixture_user/games/{ym}").mock(
            return_value=httpx.Response(200, json=payload, headers={"ETag": f'"{ym}"'})
        )


@pytest.mark.integration
@respx.mock
@pytest.mark.asyncio
async def test_ingest_persists_games_and_moves(db):
    _mock_api()
    async with ChessComClient(base_url=BASE) as client:
        result = await ingest_recent(db, "fixture_user", max_games=100, max_months=3, client=client)
    assert result.games_fetched > 20
    assert len(result.new_game_ids) == result.games_fetched - result.skipped
    assert result.skipped >= 3  # variants + short games
    assert db.scalar(select(func.count()).select_from(User)) == 1
    assert (
        db.scalar(select(func.count()).select_from(Game)) == result.games_fetched - result.skipped
    )
    assert db.scalar(select(func.count()).select_from(Move)) > 100
    # Every move replays correctly.
    import chess

    for game in db.scalars(select(Game)):
        board = chess.Board()
        moves = list(db.scalars(select(Move).where(Move.game_id == game.id).order_by(Move.ply)))
        assert moves
        assert moves[0].is_user_move == (moves[0].color == game.user_color)
        for move in moves:
            assert move.fen_before == board.fen()
            board.push_uci(move.uci)
            assert move.fen_after == board.fen()


@pytest.mark.integration
@respx.mock
@pytest.mark.asyncio
async def test_ingest_is_idempotent_and_uses_etags(db):
    _mock_api()
    async with ChessComClient(base_url=BASE) as client:
        first = await ingest_recent(db, "fixture_user", max_games=100, max_months=3, client=client)
        counts = (
            db.scalar(select(func.count()).select_from(Game)),
            db.scalar(select(func.count()).select_from(Move)),
        )
        # Second run must make conditional requests; answer 304 for any ETag.
        for ym in MONTHS:
            respx.get(f"{BASE}/player/fixture_user/games/{ym}").mock(
                return_value=httpx.Response(304, headers={"ETag": f'"{ym}"'})
            )
        second = await ingest_recent(db, "fixture_user", max_games=100, max_months=3, client=client)

    assert first.new_game_ids
    assert second.new_game_ids == []
    assert second.not_modified_months == 3
    assert (
        db.scalar(select(func.count()).select_from(Game)),
        db.scalar(select(func.count()).select_from(Move)),
    ) == counts
    caches = list(db.scalars(select(ArchiveCache)))
    assert len(caches) == 3
    assert all(cache.complete for cache in caches)


@pytest.mark.integration
@respx.mock
@pytest.mark.asyncio
async def test_ingest_resumes_a_partially_fetched_month(db):
    _mock_api()
    async with ChessComClient(base_url=BASE) as client:
        first = await ingest_recent(db, "fixture_user", max_games=5, max_months=3, client=client)
        newest = next(iter(MONTHS))
        cache = db.scalar(select(ArchiveCache).where(ArchiveCache.archive_url.endswith(newest)))
        assert cache is not None
        assert cache.complete is False

        second = await ingest_recent(db, "fixture_user", max_games=5, max_months=3, client=client)

    assert len(first.new_game_ids) == 5
    assert len(second.new_game_ids) == 5
    assert set(first.new_game_ids).isdisjoint(second.new_game_ids)
    assert db.scalar(select(func.count()).select_from(Game)) == len(
        set(first.new_game_ids) | set(second.new_game_ids)
    )


@pytest.mark.integration
@respx.mock
@pytest.mark.asyncio
async def test_ingest_respects_max_games(db):
    _mock_api()
    async with ChessComClient(base_url=BASE) as client:
        result = await ingest_recent(db, "fixture_user", max_games=5, max_months=3, client=client)
    # Skipped (unplayable) games do not count toward the new-game budget.
    assert len(result.new_game_ids) == 5
    assert result.games_fetched >= 5
    assert db.scalar(select(func.count()).select_from(Game)) == len(result.new_game_ids)


@pytest.mark.integration
@respx.mock
@pytest.mark.asyncio
async def test_ingest_unknown_user(db):
    respx.get(f"{BASE}/player/nobody/games/archives").mock(return_value=httpx.Response(404))
    async with ChessComClient(base_url=BASE) as client:
        with pytest.raises(UserNotFound):
            await ingest_recent(db, "nobody", client=client)
