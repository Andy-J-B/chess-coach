"""End-to-end pipeline smoke test: ingest → analyse → tag → score → drill → coach."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from app.analysis.engine_pool import EnginePool
from app.analysis.move_analyzer import run as analyse
from app.coach.service import explain_profile
from app.core.config import settings
from app.db.models import Game, Move, SkillScore
from app.db.repositories import get_or_create_user, upsert_game
from app.ingestion.chesscom_client import ChessComGame, ChessComPlayer
from app.ingestion.pgn_parser import parse_game
from app.ingestion.service import _game_values, _insert_moves
from app.scenarios.generator import generate
from app.scoring.service import run as score
from app.tagging.tagger import tag_game
from app.tagging.weakness import run as aggregate_weaknesses
from sqlalchemy import select

USERNAME = "fixture_user"
PGN = """[Event "E2E blunder"]
[Site "https://www.chess.com/game/demo"]
[Date "2026.11.26"]
[White "fixture_user"]
[Black "opponent"]
[Result "0-1"]
[TimeControl "180+2"]
[Termination "Normal"]

1. e4 {[%clk 0:02:57]} e5 {[%clk 0:02:55]} 2. Qh5 {[%clk 0:02:51]}
Nc6 {[%clk 0:02:47]} 3. Qxe5+ {[%clk 0:02:41]} Nxe5 {[%clk 0:02:39]}
0-1
"""


def _has_stockfish() -> bool:
    return bool(shutil.which(settings.stockfish_path) or Path(settings.stockfish_path).exists())


def _seed_game(db) -> tuple[int, int]:
    chesscom = ChessComGame(
        uuid="e2e-blunder",
        url="https://www.chess.com/game/e2e-blunder",
        pgn=PGN,
        time_control="180+2",
        time_class="blitz",
        rated=False,
        rules="chess",
        white=ChessComPlayer(username=USERNAME, rating=1200, result="checkmated"),
        black=ChessComPlayer(username="opponent", rating=1190, result="win"),
    )
    parsed = parse_game(chesscom, USERNAME)
    user = get_or_create_user(db, USERNAME)
    db.flush()
    game, _ = upsert_game(db, user.id, _game_values(parsed))
    _insert_moves(db, game.id, parsed)
    db.flush()
    return user.id, game.id


@pytest.mark.integration
@pytest.mark.engine
def test_full_pipeline_from_ingested_pgn_to_grounded_explanation(db):
    if not _has_stockfish():
        pytest.skip("Stockfish not installed")

    user_id, game_id = _seed_game(db)
    engine = EnginePool()
    try:
        analyse(db, user_id, [game_id], depth=10, engine=engine)
        tag_game(db, game_id)
        db.flush()
        aggregate_weaknesses(db, user_id, [game_id])
        score(db, user_id, [game_id])
        scenarios = generate(db, user_id, count=3, engine=engine, depth=10)
        db.flush()
    finally:
        engine.close()

    game = db.get(Game, game_id)
    assert game is not None and game.ingest_status in {"analyzed", "tagged"}

    moves = list(db.scalars(select(Move).where(Move.game_id == game_id).order_by(Move.ply)))
    assert moves
    assert all(move.eval_before_cp is not None for move in moves)
    assert any(move.classification == "blunder" for move in moves)

    skill_rows = list(db.scalars(select(SkillScore).where(SkillScore.user_id == user_id)))
    assert skill_rows
    assert any(row.scope_key == "all" for row in skill_rows)

    assert isinstance(scenarios, list)
    assert len(scenarios) >= 1

    explanation = explain_profile(db, user_id)
    assert explanation.used_fallback is True
    assert explanation.validated is True
    assert explanation.what_happened
