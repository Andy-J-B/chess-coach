"""Thin async Chess.com PubAPI client.

We deliberately do not depend on third-party wrappers: we need ETag control,
serialized host access and bounded retries (docs/01).
"""

from __future__ import annotations

import asyncio
import logging
import random
from dataclasses import dataclass

import httpx
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.errors import RateLimited, UserNotFound
from app.core.timing import incr, timed

logger = logging.getLogger(__name__)


class ChessComPlayer(BaseModel):
    username: str
    rating: int | None = None
    result: str | None = None


class ChessComGame(BaseModel):
    url: str = ""
    pgn: str = ""
    time_control: str = ""
    time_class: str = ""
    rated: bool = False
    rules: str = "chess"
    end_time: int | None = None
    uuid: str
    white: ChessComPlayer
    black: ChessComPlayer
    accuracies: dict[str, float] | None = None
    initial_setup: str | None = None
    fen: str | None = None
    eco: str | None = None
    opening: str | None = None


class MonthResponse(BaseModel):
    games: list[ChessComGame] = Field(default_factory=list)
    etag: str | None = None
    not_modified: bool = False


class ArchivesResponse(BaseModel):
    archives: list[str] = Field(default_factory=list)


@dataclass
class _RawResponse:
    status_code: int
    json: dict[str, object] | None
    etag: str | None


class ChessComClient:
    """One serialized request at a time per host, with retry/backoff."""

    def __init__(
        self,
        *,
        user_agent: str | None = None,
        base_url: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.user_agent = user_agent or settings.chesscom_user_agent
        self.base_url = (base_url or settings.chesscom_base_url).rstrip("/")
        self.timeout = timeout or settings.chesscom_timeout_s
        self.max_retries = max_retries if max_retries is not None else settings.chesscom_max_retries
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={"User-Agent": self.user_agent, "Accept": "application/json"},
            timeout=self.timeout,
            follow_redirects=True,
            transport=transport,
        )
        self._host_lock = asyncio.Lock()

    async def __aenter__(self) -> ChessComClient:
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _get(self, path: str, *, etag: str | None = None) -> _RawResponse:
        headers = {"If-None-Match": etag} if etag else {}
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            incr("chesscom.requests")
            async with self._host_lock:  # Chess.com asks for no parallel hammering
                with timed("chesscom.request"):
                    response = await self._client.get(path, headers=headers)
            if response.status_code == 304:
                return _RawResponse(304, None, response.headers.get("ETag") or etag)
            if response.status_code == 404:
                raise UserNotFound(f"Chess.com player/archive not found: {path}")
            if response.status_code in {410, 301, 302}:
                return _RawResponse(response.status_code, None, None)
            if response.status_code == 429 or response.status_code >= 500:
                retry_after = _retry_after_seconds(response.headers.get("Retry-After"))
                delay = retry_after if retry_after is not None else _backoff(attempt)
                logger.warning(
                    "Chess.com %s on %s, retrying in %.1fs", response.status_code, path, delay
                )
                if attempt >= self.max_retries:
                    if response.status_code == 429:
                        raise RateLimited("Chess.com rate limit exceeded")
                    response.raise_for_status()
                incr("chesscom.retries")
                await asyncio.sleep(delay)
                continue
            response.raise_for_status()
            try:
                payload = response.json()
            except ValueError:
                payload = None
            return _RawResponse(response.status_code, payload, response.headers.get("ETag"))
        raise RuntimeError(f"Chess.com request failed after retries: {last_exc}")

    async def list_archives(self, username: str) -> list[str]:
        username = username.strip().lower()
        raw = await self._get(f"/player/{username}/games/archives")
        if not raw.json:
            return []
        return ArchivesResponse.model_validate(raw.json).archives

    async def get_month(
        self, username: str, year: int, month: int, *, etag: str | None = None
    ) -> MonthResponse:
        username = username.strip().lower()
        raw = await self._get(
            f"/player/{username}/games/{year}/{month:02d}",
            etag=etag,
        )
        if raw.status_code == 304:
            return MonthResponse(etag=raw.etag, not_modified=True)
        if raw.status_code in {410, 301, 302} or not raw.json:
            return MonthResponse(etag=raw.etag)
        items = raw.json.get("games", [])
        games = (
            [ChessComGame.model_validate(item) for item in items] if isinstance(items, list) else []
        )
        return MonthResponse(games=games, etag=raw.etag)

    async def get_player(self, username: str) -> dict[str, object]:
        raw = await self._get(f"/player/{username.strip().lower()}")
        return raw.json or {}


def _backoff(attempt: int) -> float:
    base: float = min(8.0, 0.5 * (2**attempt))
    jitter: float = random.uniform(0, base * 0.25)
    return base + jitter


def _retry_after_seconds(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        return None
