"""Small shared repository helpers."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Game, User


def normalize_username(username: str) -> str:
    return username.strip().lower()


def get_user(session: Session, username: str) -> User | None:
    return session.scalar(
        select(User).where(User.chesscom_username == normalize_username(username))
    )


def get_or_create_user(session: Session, username: str) -> User:
    username = normalize_username(username)
    user = get_user(session, username)
    if user is None:
        user = User(chesscom_username=username)
        session.add(user)
        session.flush()
    return user


def touch_sync(session: Session, user: User) -> None:
    user.last_synced_at = datetime.now(UTC)


def upsert_game(session: Session, user_id: int, values: dict[str, Any]) -> tuple[Game, bool]:
    """Upsert by chesscom_uuid. Returns (game, created)."""

    existing = session.scalar(select(Game).where(Game.chesscom_uuid == values["chesscom_uuid"]))
    if existing is not None:
        for key, value in values.items():
            if key in {"chesscom_uuid", "user_id"}:
                continue
            if value is not None:
                setattr(existing, key, value)
        return existing, False
    game = Game(user_id=user_id, **values)
    session.add(game)
    session.flush()
    return game, True
