"""Request dependencies: DB session, user lookup, cursor pagination, rate limit."""

from __future__ import annotations

import base64
import binascii
import time
from collections import defaultdict, deque
from datetime import datetime
from threading import Lock

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.errors import RateLimited, UserNotSynced, ValidationFailed
from app.db.models import User
from app.db.repositories import get_user

# Re-exported for routers so tests override one dependency name.
from app.db.session import get_session

__all__ = [
    "SyncRateLimiter",
    "decode_cursor",
    "encode_cursor",
    "get_session",
    "require_user",
]


def require_user(session: Session, username: str) -> User:
    user = get_user(session, username)
    if user is None or user.last_synced_at is None:
        raise UserNotSynced(
            f"{username!r} has not been synced yet. POST /api/users/{username}/sync first."
        )
    return user


def encode_cursor(end_time: datetime, game_id: int) -> str:
    raw = f"{end_time.isoformat()}|{game_id}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, int]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        raw = base64.urlsafe_b64decode(padded).decode()
        stamp, game_id = raw.rsplit("|", 1)
        return datetime.fromisoformat(stamp), int(game_id)
    except (ValueError, UnicodeDecodeError, binascii.Error) as exc:
        raise ValidationFailed("invalid pagination cursor") from exc


class SyncRateLimiter:
    """Tiny in-process per-IP limiter for the expensive sync endpoint."""

    def __init__(self, per_hour: int) -> None:
        self.per_hour = per_hour
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, request: Request) -> None:
        client = request.client.host if request.client else "unknown"
        now = time.monotonic()
        with self._lock:
            hits = self._hits[client]
            while hits and now - hits[0] > 3600:
                hits.popleft()
            if len(hits) >= self.per_hour:
                raise RateLimited("too many sync requests; try again later")
            hits.append(now)
