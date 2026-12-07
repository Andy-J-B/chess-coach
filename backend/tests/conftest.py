"""Shared pytest fixtures.

Tests that need a database are marked `integration` and use a dedicated
`chess_test` database created on demand. Each test runs inside a transaction
that is rolled back afterwards.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Iterator
from urllib.parse import urlparse

import httpx
import psycopg
import pytest
from app.api.deps import SyncRateLimiter
from app.api.main import app
from app.api.routers import users as users_router
from app.db.models import Base, Game, Move, User
from app.db.session import get_session
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker


def _test_database_url() -> str:
    url = os.getenv("TEST_DATABASE_URL")
    if url:
        return url
    from app.core.config import settings

    parsed = urlparse(settings.database_url.replace("+psycopg", ""))
    return f"postgresql+psycopg://{parsed.username}:{parsed.password}@{parsed.hostname}:{parsed.port}/chess_test"


def _ensure_database(url: str) -> None:
    parsed = urlparse(url.replace("+psycopg", ""))
    admin = (
        f"postgresql://{parsed.username}:{parsed.password}@{parsed.hostname}:{parsed.port}/postgres"
    )
    dbname = parsed.path.lstrip("/")
    with psycopg.connect(admin, autocommit=True) as conn:
        exists = conn.execute("select 1 from pg_database where datname = %s", (dbname,)).fetchone()
        if not exists:
            conn.execute(f'CREATE DATABASE "{dbname}"')


@pytest.fixture(scope="session")
def engine():
    url = _test_database_url()
    try:
        _ensure_database(url)
    except psycopg.OperationalError as exc:  # pragma: no cover - environment guard
        pytest.skip(f"PostgreSQL test database unavailable: {exc}")
    eng = create_engine(url, pool_pre_ping=True, future=True)
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def db(engine) -> Iterator[Session]:
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, expire_on_commit=False, autoflush=False)
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture()
def user(db: Session) -> User:
    u = User(chesscom_username="testuser")
    db.add(u)
    db.flush()
    return u


@pytest.fixture()
def game(db: Session, user: User) -> Game:
    g = Game(
        user_id=user.id,
        chesscom_uuid="test-game-1",
        pgn="1. e4 e5 2. Nf3 Nc6 3. Bb5 a6",
        time_class="blitz",
        time_control="180+2",
        rated=True,
        rules="chess",
        user_color="white",
        white_username="testuser",
        black_username="opponent",
        white_rating=1200,
        black_rating=1200,
        user_result="win",
    )
    db.add(g)
    db.flush()
    return g


@pytest.fixture()
def simple_game(db: Session, user: User) -> Game:
    """A tiny replayed game (1.e4 e5 2.Nf3 Nc6) with move rows."""

    import chess

    board = chess.Board()
    g = Game(
        user_id=user.id,
        chesscom_uuid="simple-game",
        pgn="1. e4 e5 2. Nf3 Nc6",
        time_class="blitz",
        time_control="180+2",
        rated=True,
        rules="chess",
        user_color="white",
        white_username="testuser",
        black_username="opponent",
        white_rating=1200,
        black_rating=1200,
        user_result="draw",
    )
    db.add(g)
    db.flush()
    for ply, uci in enumerate(["e2e4", "e7e5", "g1f3", "b8c6"], start=1):
        move = chess.Move.from_uci(uci)
        before = board.fen()
        san = board.san(move)
        board.push(move)
        db.add(
            Move(
                game_id=g.id,
                ply=ply,
                color="white" if ply % 2 == 1 else "black",
                san=san,
                uci=uci,
                fen_before=before,
                fen_after=board.fen(),
                is_user_move=ply % 2 == 1,
            )
        )
    db.flush()
    return g


@pytest.fixture()
async def api(engine) -> AsyncIterator[tuple[httpx.AsyncClient, sessionmaker[Session]]]:
    """ASGI app wired to the test database inside one rolled-back transaction."""

    connection = engine.connect()
    transaction = connection.begin()
    factory = sessionmaker(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
        autoflush=False,
    )

    def override_get_session():
        session = factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[get_session] = override_get_session
    users_router.limiter = SyncRateLimiter(1000)
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client, factory
    finally:
        app.dependency_overrides.pop(get_session, None)
        transaction.rollback()
        connection.close()
