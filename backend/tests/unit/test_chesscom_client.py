import json
from pathlib import Path

import httpx
import pytest
import respx
from app.core.errors import RateLimited, UserNotFound
from app.ingestion.chesscom_client import ChessComClient

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "chesscom"
BASE = "https://api.chess.com/pub"
ARCHIVES = json.loads((FIXTURES / "archives.json").read_text())["archives"]
MONTH = json.loads((FIXTURES / "2026_11.json").read_text())


@respx.mock
@pytest.mark.asyncio
async def test_list_archives_and_month():
    respx.get(f"{BASE}/player/fixture_user/games/archives").mock(
        return_value=httpx.Response(200, json={"archives": ARCHIVES})
    )
    respx.get(f"{BASE}/player/fixture_user/games/2026/11").mock(
        return_value=httpx.Response(200, json=MONTH, headers={"ETag": '"abc"'})
    )
    async with ChessComClient(base_url=BASE) as client:
        archives = await client.list_archives("fixture_user")
        assert archives == ARCHIVES
        month = await client.get_month("fixture_user", 2026, 11)
        assert month.etag == '"abc"'
        assert len(month.games) == 16
        assert not month.not_modified


@respx.mock
@pytest.mark.asyncio
async def test_304_uses_etag_and_marks_not_modified():
    route = respx.get(f"{BASE}/player/fixture_user/games/2026/11").mock(
        return_value=httpx.Response(304, headers={"ETag": '"abc"'})
    )
    async with ChessComClient(base_url=BASE) as client:
        month = await client.get_month("fixture_user", 2026, 11, etag='"abc"')
    assert month.not_modified
    assert route.calls[0].request.headers["If-None-Match"] == '"abc"'


@respx.mock
@pytest.mark.asyncio
async def test_404_raises_user_not_found():
    respx.get(f"{BASE}/player/nobody/games/archives").mock(
        return_value=httpx.Response(404, json={})
    )
    async with ChessComClient(base_url=BASE) as client:
        with pytest.raises(UserNotFound):
            await client.list_archives("nobody")


@respx.mock
@pytest.mark.asyncio
async def test_429_retries_then_succeeds():
    route = respx.get(f"{BASE}/player/fixture_user/games/archives")
    route.side_effect = [
        httpx.Response(429, headers={"Retry-After": "0"}),
        httpx.Response(200, json={"archives": ARCHIVES}),
    ]
    async with ChessComClient(base_url=BASE, max_retries=2) as client:
        archives = await client.list_archives("fixture_user")
    assert archives == ARCHIVES
    assert route.call_count == 2


@respx.mock
@pytest.mark.asyncio
async def test_429_exhausted_raises_rate_limited():
    respx.get(f"{BASE}/player/fixture_user/games/archives").mock(
        return_value=httpx.Response(429, headers={"Retry-After": "0"})
    )
    async with ChessComClient(base_url=BASE, max_retries=1) as client:
        with pytest.raises(RateLimited):
            await client.list_archives("fixture_user")


@respx.mock
@pytest.mark.asyncio
async def test_410_returns_empty_month():
    respx.get(f"{BASE}/player/fixture_user/games/2026/11").mock(return_value=httpx.Response(410))
    async with ChessComClient(base_url=BASE) as client:
        month = await client.get_month("fixture_user", 2026, 11)
    assert month.games == []
    assert not month.not_modified
