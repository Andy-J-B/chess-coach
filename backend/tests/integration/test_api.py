"""HTTP contract tests against the ASGI app and test database (docs/07 §C)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import chess
import pytest
from app.api.main import app
from app.core.types import SkillDimensionScore
from app.db.models import (
    Game,
    GameStats,
    Move,
    MoveTag,
    Scenario,
    ScenarioAttempt,
    SkillScore,
    User,
    WeaknessProfile,
)
from sqlalchemy import select

pytestmark = pytest.mark.integration


def _seed_user(factory, username: str = "testuser") -> User:
    with factory() as session:
        user = User(
            chesscom_username=username,
            last_synced_at=datetime.now(UTC),
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        return user


def _seed_game(factory, user_id: int, uuid: str, **fields) -> Game:
    with factory() as session:
        game = Game(
            user_id=user_id,
            chesscom_uuid=uuid,
            pgn="1. e4 e5",
            time_class=fields.pop("time_class", "blitz"),
            time_control="300+0",
            user_color=fields.pop("user_color", "white"),
            user_result=fields.pop("user_result", "win"),
            white_username="testuser",
            black_username="opponent",
            white_rating=fields.pop("white_rating", 1500),
            black_rating=fields.pop("black_rating", 1520),
            opening_name=fields.pop("opening_name", "Italian Game"),
            end_time=fields.pop("end_time", datetime.now(UTC)),
            **fields,
        )
        session.add(game)
        session.commit()
        session.refresh(game)
        return game


def _seed_move(
    factory,
    game_id: int,
    ply: int = 1,
    *,
    classification: str = "blunder",
    tag: str = "hung_piece",
    role: str = "mistake_cause",
    win_loss: float = 20.0,
) -> Move:
    board = chess.Board()
    move = chess.Move.from_uci("e2e4")
    fen_before = board.fen()
    board.push(move)
    with factory() as session:
        row = Move(
            game_id=game_id,
            ply=ply,
            color="white",
            san="e4",
            uci="e2e4",
            fen_before=fen_before,
            fen_after=board.fen(),
            eval_after_cp=-250,
            win_before=55.0,
            win_after=55.0 - win_loss,
            win_loss=win_loss,
            accuracy=40.0,
            classification=classification,
            phase="opening",
            clock_ms_after=290_000,
            is_user_move=True,
            best_uci="d2d4",
            best_pv_uci=["d2d4", "d7d5"],
        )
        session.add(row)
        session.flush()
        session.add(MoveTag(move_id=row.id, tag=tag, role=role, details={"value": 5}))
        session.commit()
        session.refresh(row)
        return row


async def test_health(api) -> None:
    client, _ = api
    response = await client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["db"] is True
    assert isinstance(body["stockfish"], bool)
    assert body["status"] in {"ok", "degraded"}

    # Operators/containers use the documented root probe; the OpenAPI contract
    # keeps the canonical `/api/health` route.
    alias = await client.get("/health")
    assert alias.status_code == 200
    assert alias.json() == body


async def test_sync_creates_single_flight_job(api) -> None:
    client, _ = api
    first = await client.post("/api/users/NewPlayer/sync", json={})
    assert first.status_code == 202
    job_id = first.json()["job_id"]

    second = await client.post("/api/users/newplayer/sync", json={"max_games": 10})
    assert second.status_code == 202
    assert second.json()["job_id"] == job_id

    job = await client.get(f"/api/jobs/{job_id}")
    assert job.status_code == 200
    body = job.json()
    assert body["status"] == "queued"
    assert body["progress"] == 0.0
    assert job.headers["cache-control"] == "no-store"
    etag = job.headers["etag"]
    cached = await client.get(f"/api/jobs/{job_id}", headers={"If-None-Match": etag})
    assert cached.status_code == 304


async def test_unsynced_user_returns_problem_json(api) -> None:
    client, factory = api
    with factory() as session:
        session.add(User(chesscom_username="never-synced"))
        session.commit()

    response = await client.get("/api/users/never-synced/games")
    assert response.status_code == 404
    body = response.json()
    assert set(body) == {"type", "title", "status", "detail", "code"}
    assert body["code"] == "user_not_synced"

    missing = await client.get("/api/games/999999")
    assert missing.status_code == 404
    assert missing.json()["code"] == "not_found"


async def test_games_pagination_and_filters(api) -> None:
    client, factory = api
    user = _seed_user(factory)
    now = datetime.now(UTC)
    for index in range(3):
        _seed_game(
            factory,
            user.id,
            f"game-{index}",
            time_class="rapid" if index == 2 else "blitz",
            end_time=now + timedelta(minutes=index),
        )

    first = await client.get(f"/api/users/{user.chesscom_username}/games?limit=2")
    assert first.status_code == 200
    body = first.json()
    assert len(body["items"]) == 2
    assert body["items"][0]["time_class"] == "rapid"
    assert body["next_cursor"]

    second = await client.get(
        f"/api/users/{user.chesscom_username}/games?limit=2&cursor={body['next_cursor']}"
    )
    assert second.status_code == 200
    assert len(second.json()["items"]) == 1
    assert second.json()["next_cursor"] is None

    filtered = await client.get(f"/api/users/{user.chesscom_username}/games?time_class=blitz")
    assert {item["time_class"] for item in filtered.json()["items"]} == {"blitz"}

    bad = await client.get(f"/api/users/{user.chesscom_username}/games?cursor=not-base64")
    assert bad.status_code == 422
    assert bad.json()["code"] == "validation_failed"


async def test_game_detail_serialisation(api) -> None:
    client, factory = api
    user = _seed_user(factory)
    game = _seed_game(factory, user.id, "detail-game", analysis_depth=16)
    move = _seed_move(factory, game.id)

    with factory() as session:
        session.add(
            GameStats(
                game_id=game.id,
                accuracy_white=61.5,
                accuracy_black=70.0,
                acpl_white=42.5,
                acpl_black=55.0,
                blunders_user=1,
                mistakes_user=2,
                inaccuracies_user=3,
            )
        )
        session.commit()

    response = await client.get(f"/api/games/{game.id}")
    assert response.status_code == 200
    body = response.json()
    assert body["accuracy_user"] == pytest.approx(61.5)
    assert body["accuracy_opponent"] == pytest.approx(70.0)
    assert body["acpl_user"] == pytest.approx(42.5)
    assert body["acpl_opponent"] == pytest.approx(55.0)
    assert body["mistakes_user"] == 2
    assert body["inaccuracies_user"] == 3
    assert body["analysis_depth"] == 16
    assert body["opponent"] == "opponent"
    assert body["user_rating"] == 1500
    assert len(body["moves"]) == 1
    move_body = body["moves"][0]
    assert move_body["id"] == move.id
    assert move_body["eval"] == {"cp": -250, "mate": None}
    assert move_body["best_san"] == "d4"
    assert move_body["tags"][0]["tag"] == "hung_piece"
    assert move_body["is_user_move"] is True

    listed = await client.get(f"/api/users/{user.chesscom_username}/games")
    assert listed.status_code == 200
    item = listed.json()["items"][0]
    assert item["accuracy_user"] == pytest.approx(61.5)
    assert item["accuracy_opponent"] == pytest.approx(70.0)
    assert item["acpl_user"] == pytest.approx(42.5)
    assert item["mistakes_user"] == 2
    assert item["analysis_depth"] == 16


async def test_skills_and_weaknesses(api) -> None:
    client, factory = api
    user = _seed_user(factory)
    game = _seed_game(factory, user.id, "stats-game")
    move = _seed_move(factory, game.id)

    dimension = SkillDimensionScore(
        key="tactics",
        score=42.0,
        baseline_score=55.0,
        delta_vs_baseline=-13.0,
        trend=2.0,
        sample_size=120,
        confidence="medium",
        components={"blunder_rate": 1.2},
        baseline_source="opponents",
        baseline_estimated=False,
    )
    with factory() as session:
        session.add(
            SkillScore(
                user_id=user.id,
                scope_key="all",
                window_games=20,
                dimensions=[dimension.model_dump()],
            )
        )
        session.add(
            WeaknessProfile(
                user_id=user.id,
                scope_key="all",
                window_games=20,
                items=[
                    {
                        "key": "tag:missed_fork",
                        "category": "tactic",
                        "label": "Missed forks",
                        "occurrences": 4,
                        "sample_size": 40,
                        "rate": 0.1,
                        "avg_win_loss": 12.0,
                        "severity": 1.2,
                        "example_move_ids": [move.id],
                        "low_confidence": False,
                    }
                ],
            )
        )
        session.commit()

    skills = await client.get(f"/api/users/{user.chesscom_username}/skills")
    assert skills.status_code == 200
    assert skills.json()["dimensions"][0]["key"] == "tactics"
    assert skills.json()["window_games"] == 20
    assert skills.headers["cache-control"].startswith("private")

    weaknesses = await client.get(f"/api/users/{user.chesscom_username}/weaknesses")
    assert weaknesses.status_code == 200
    assert weaknesses.json()["items"][0]["key"] == "tag:missed_fork"

    summary = await client.get(f"/api/users/{user.chesscom_username}/summary")
    assert summary.status_code == 200
    assert summary.json()["summary"]["used_fallback"] is True


async def test_mistake_review_returns_navigable_positions(api) -> None:
    client, factory = api
    user = _seed_user(factory)
    blitz = _seed_game(
        factory,
        user.id,
        "review-blitz",
        time_class="blitz",
        end_time=datetime.now(UTC) - timedelta(days=1),
    )
    rapid = _seed_game(
        factory,
        user.id,
        "review-rapid",
        time_class="rapid",
        end_time=datetime.now(UTC),
    )
    worst = _seed_move(
        factory,
        blitz.id,
        ply=11,
        classification="blunder",
        tag="fork",
        role="missed_opportunity",
        win_loss=31.0,
    )
    lesser = _seed_move(
        factory,
        rapid.id,
        ply=5,
        classification="mistake",
        tag="fork",
        role="missed_opportunity",
        win_loss=14.0,
    )
    ignored = _seed_move(
        factory,
        rapid.id,
        ply=7,
        classification="good",
        tag="hung_piece",
        role="context",
        win_loss=1.0,
    )
    with factory() as session:
        scenario = Scenario(
            user_id=user.id,
            fen=worst.fen_before,
            fen_key="review-fen",
            side_to_move="white",
            scenario_type="missed_tactic",
            goal="win_material",
            accepted_moves=["d2d4"],
            solution_pv_uci=["d2d4", "d7d5"],
            theme_tags=["fork"],
            difficulty=2,
            source_game_id=blitz.id,
            source_ply=11,
            hint={"level1": "Look for a fork."},
        )
        session.add(scenario)
        session.commit()
        scenario_id = scenario.id

    response = await client.get(f"/api/users/{user.chesscom_username}/mistakes?sort=worst")
    assert response.status_code == 200
    body = response.json()
    assert body["sort"] == "worst"
    assert body["scope"] == "all"
    assert body["total"] == 2
    first = body["items"][0]
    assert first["move_id"] == worst.id
    assert first["game_id"] == blitz.id
    assert first["ply"] == 11
    assert first["san"] == "e4"
    assert first["best_san"] == "d4"
    assert first["classification"] == "blunder"
    assert first["win_loss"] == 31.0
    assert first["tags"] == ["fork"]
    assert first["weakness_key"] == "tag:missed_fork"
    assert first["opponent"] == "opponent"
    assert first["scenario_id"] == scenario_id
    assert all(item["move_id"] != ignored.id for item in body["items"])
    assert [item["move_id"] for item in body["items"]] == [worst.id, lesser.id]

    focused = await client.get(
        f"/api/users/{user.chesscom_username}/mistakes?weakness=tag:missed_fork&scope=rapid"
    )
    assert focused.status_code == 200
    focused_body = focused.json()
    assert focused_body["total"] == 1
    assert focused_body["items"][0]["move_id"] == lesser.id
    assert focused_body["items"][0]["weakness_key"] == "tag:missed_fork"

    recent = await client.get(f"/api/users/{user.chesscom_username}/mistakes?sort=recent")
    assert [item["move_id"] for item in recent.json()["items"]] == [lesser.id, worst.id]


async def test_scenario_flow_does_not_leak_solutions(api) -> None:
    client, factory = api
    user = _seed_user(factory)
    game = _seed_game(factory, user.id, "scenario-game", user_color="black")
    with factory() as session:
        scenario = Scenario(
            user_id=user.id,
            fen="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            fen_key="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -",
            side_to_move="white",
            scenario_type="missed_tactic",
            goal="win_material",
            accepted_moves=["d2d4"],
            solution_pv_uci=["d2d4", "d7d5"],
            theme_tags=["fork"],
            difficulty=2,
            source_game_id=game.id,
            source_ply=1,
            hint={"level1": "Look for a fork.", "level2": "Knight first."},
        )
        session.add(scenario)
        session.commit()
        session.refresh(scenario)
        scenario_id = scenario.id

    queue = await client.get(f"/api/users/{user.chesscom_username}/scenarios/queue")
    assert queue.status_code == 200
    public = queue.json()[0]
    assert "accepted_moves" not in public
    assert "solution_pv_uci" not in public
    assert public["hint_levels"] == 2
    assert public["side_to_move"] == "white"
    assert public["user_color"] == "black"

    detail = await client.get(f"/api/scenarios/{scenario_id}")
    assert detail.status_code == 200
    assert "solution_pv_uci" not in detail.json()
    assert detail.json()["user_color"] == "black"

    hint = await client.get(f"/api/scenarios/{scenario_id}/hint?level=2")
    assert hint.status_code == 200
    assert hint.json()["hint"] == "Knight first."

    wrong = await client.post(
        f"/api/scenarios/{scenario_id}/attempts",
        json={"moves_uci": ["e2e4"], "time_ms": 4000},
    )
    assert wrong.status_code == 200
    assert wrong.json()["correct"] is False
    assert wrong.json()["solution_pv"] is None

    right = await client.post(
        f"/api/scenarios/{scenario_id}/attempts",
        json={"moves_uci": ["d2d4"], "time_ms": 6000},
    )
    body = right.json()
    assert body["correct"] is True
    assert body["solution_pv"] == ["d2d4", "d7d5"]
    assert body["next_opponent_move"] == "d7d5"
    assert body["box"] == 2

    with factory() as session:
        attempts = list(
            session.scalars(
                select(ScenarioAttempt).where(ScenarioAttempt.scenario_id == scenario_id)
            )
        )
        assert len(attempts) == 2


async def test_scenario_attempt_validation(api) -> None:
    client, factory = api
    user = _seed_user(factory)
    with factory() as session:
        scenario = Scenario(
            user_id=user.id,
            fen="8/8/8/8/8/8/8/K6k w - - 0 1",
            fen_key="8/8/8/8/8/8/8/K6k w - -",
            side_to_move="white",
            scenario_type="blunder_fix",
            goal="find_best_move",
            accepted_moves=["a1a2"],
            solution_pv_uci=["a1a2"],
            theme_tags=[],
            difficulty=1,
            hint={"level1": "A king move."},
        )
        session.add(scenario)
        session.commit()
        session.refresh(scenario)
        scenario_id = scenario.id

    empty = await client.post(f"/api/scenarios/{scenario_id}/attempts", json={"moves_uci": []})
    assert empty.status_code == 422
    assert empty.json()["code"] == "validation_failed"

    reveal = await client.post(
        f"/api/scenarios/{scenario_id}/attempts",
        json={"moves_uci": [], "reveal": True},
    )
    assert reveal.status_code == 200
    assert reveal.json()["solution_pv"] == ["a1a2"]


async def test_move_explanation_fallback(api) -> None:
    client, factory = api
    user = _seed_user(factory)
    game = _seed_game(factory, user.id, "explain-game")
    move = _seed_move(factory, game.id)

    response = await client.get(f"/api/moves/{move.id}/explanation")
    assert response.status_code == 200
    body = response.json()
    assert body["used_fallback"] is True
    assert "e4" in body["headline"]


async def test_engine_move_endpoint(api, monkeypatch) -> None:
    from app.api.routers import engine as engine_router
    from app.core.types import EngineLine, EvalScore

    client, _ = api
    start = chess.Board().fen()
    monkeypatch.setattr(
        engine_router,
        "_analyse",
        lambda fen: [EngineLine(rank=1, score=EvalScore(cp=24), pv_uci=["e2e4", "e7e5"])],
    )

    response = await client.post("/api/engine/move", json={"fen": start})
    assert response.status_code == 200
    body = response.json()
    expected = chess.Board(start)
    expected.push_uci("e2e4")
    assert body["uci"] == "e2e4"
    assert body["san"] == "e4"
    assert body["fen"] == expected.fen()
    assert body["score"] == {"cp": 24, "mate": None}
    assert body["depth"] >= 1

    invalid = await client.post("/api/engine/move", json={"fen": "not a fen"})
    assert invalid.status_code == 422
    assert invalid.json()["code"] == "validation_failed"

    finished = await client.post("/api/engine/move", json={"fen": "7k/6Q1/6K1/8/8/8/8/8 b - - 0 1"})
    assert finished.status_code == 422
    assert finished.json()["code"] == "validation_failed"

    monkeypatch.setattr(engine_router, "_analyse", lambda fen: [])
    unavailable = await client.post("/api/engine/move", json={"fen": start})
    assert unavailable.status_code == 503
    assert unavailable.json()["code"] == "engine_unavailable"


async def test_engine_evaluate_endpoint(api, monkeypatch) -> None:
    from app.api.routers import engine as engine_router
    from app.core.types import EngineLine, EvalScore

    client, _ = api
    start = chess.Board().fen()
    after_d4_board = chess.Board(start)
    after_d4_board.push_uci("d2d4")
    after_d4 = after_d4_board.fen()

    def fake_analyse(fen: str, multipv: int = 1) -> list[EngineLine]:
        if fen == start:
            return [
                EngineLine(rank=1, score=EvalScore(cp=100), pv_uci=["e2e4", "e7e5"]),
                EngineLine(rank=2, score=EvalScore(cp=80), pv_uci=["d2d4"]),
                EngineLine(rank=3, score=EvalScore(cp=50), pv_uci=["g1f3"]),
            ]
        if fen == after_d4 and multipv == 1:
            return [EngineLine(rank=1, score=EvalScore(cp=-500), pv_uci=["d7d5"])]
        raise AssertionError(f"unexpected engine request: {fen} {multipv}")

    monkeypatch.setattr(engine_router, "_analyse", fake_analyse)

    position = await client.post("/api/engine/evaluate", json={"fen": start})
    assert position.status_code == 200
    body = position.json()
    assert body["fen"] == start
    assert body["side_to_move"] == "white"
    assert body["played"] is None
    assert [line["san"] for line in body["lines"]] == ["e4", "d4", "Nf3"]
    assert [line["rank"] for line in body["lines"]] == [1, 2, 3]
    assert body["lines"][0]["score"] == {"cp": 100, "mate": None}

    best = await client.post("/api/engine/evaluate", json={"fen": start, "move": "e2e4"})
    assert best.status_code == 200
    played_best = best.json()["played"]
    assert played_best["played_best"] is True
    assert played_best["classification"] == "best"
    assert played_best["cp_loss"] == 0
    assert played_best["best_san"] == "e4"

    worse = await client.post("/api/engine/evaluate", json={"fen": start, "move": "d2d4"})
    assert worse.status_code == 200
    played_worse = worse.json()["played"]
    assert played_worse["played_best"] is False
    assert played_worse["classification"] == "blunder"
    assert played_worse["cp_loss"] == 600
    assert played_worse["best_san"] == "e4"

    illegal = await client.post("/api/engine/evaluate", json={"fen": start, "move": "e7e5"})
    assert illegal.status_code == 422
    assert illegal.json()["code"] == "validation_failed"

    invalid = await client.post("/api/engine/evaluate", json={"fen": "not a fen"})
    assert invalid.status_code == 422
    assert invalid.json()["code"] == "validation_failed"


async def test_play_ratings_use_latest_rated_game_and_time_classes(api) -> None:
    client, factory = api
    user = _seed_user(factory, "rateduser")
    now = datetime.now(UTC)
    _seed_game(
        factory,
        user.id,
        "rapid-old",
        rated=True,
        time_class="rapid",
        white_rating=1100,
        black_rating=1090,
        end_time=now - timedelta(days=3),
    )
    _seed_game(
        factory,
        user.id,
        "blitz-latest",
        rated=True,
        time_class="blitz",
        white_rating=1350,
        black_rating=1330,
        end_time=now - timedelta(hours=1),
    )
    _seed_game(
        factory,
        user.id,
        "unrated-newer",
        rated=False,
        time_class="blitz",
        white_rating=1900,
        black_rating=1880,
        end_time=now,
    )
    _seed_game(
        factory,
        user.id,
        "blitz-older",
        rated=True,
        time_class="blitz",
        white_rating=1200,
        black_rating=1190,
        end_time=now - timedelta(days=1),
    )
    _seed_game(
        factory,
        user.id,
        "rapid-latest",
        rated=True,
        time_class="rapid",
        user_color="black",
        white_rating=1400,
        black_rating=1325,
        end_time=now - timedelta(days=2),
    )

    response = await client.get("/api/users/rateduser/play-ratings")
    assert response.status_code == 200
    body = response.json()
    assert body["latest_rated"]["rating"] == 1350
    assert body["latest_rated"]["time_class"] == "blitz"
    by_class = {item["time_class"]: item["rating"] for item in body["by_time_class"]}
    assert by_class == {"rapid": 1325, "blitz": 1350}

    missing = await client.get("/api/users/nobody/play-ratings")
    assert missing.status_code == 404


async def test_opponent_move_endpoint_is_stateless_seeded_and_legal(api, monkeypatch) -> None:
    from app.api.routers import engine as engine_router
    from app.core.types import EngineLine, EvalScore

    client, _ = api
    start = chess.Board().fen()
    monkeypatch.setattr(
        engine_router,
        "_analyse_opponent",
        lambda fen, target: [
            EngineLine(rank=1, score=EvalScore(cp=50), pv_uci=["e2e4"]),
            EngineLine(rank=2, score=EvalScore(cp=-300), pv_uci=["g2g4"]),
        ],
    )

    first = await client.post(
        "/api/engine/opponent-move",
        json={"fen": start, "target_elo": 1200, "seed": "game-seed-1"},
    )
    again = await client.post(
        "/api/engine/opponent-move",
        json={"fen": start, "target_elo": 1200, "seed": "game-seed-1"},
    )
    assert first.status_code == 200
    assert first.json() == again.json()
    body = first.json()
    board = chess.Board(start)
    assert chess.Move.from_uci(body["uci"]) in board.legal_moves
    assert body["target_elo"] == 1200
    assert body["policy_version"] == "elo-softmax-v1"

    invalid_target = await client.post(
        "/api/engine/opponent-move",
        json={"fen": start, "target_elo": 100, "seed": "game-seed-1"},
    )
    assert invalid_target.status_code == 422
    short_seed = await client.post(
        "/api/engine/opponent-move",
        json={"fen": start, "target_elo": 1200, "seed": "short"},
    )
    assert short_seed.status_code == 422


def test_openapi_snapshot_matches_committed_schema() -> None:
    import json
    from pathlib import Path

    snapshot = Path(__file__).resolve().parents[1] / "fixtures" / "openapi.json"
    current = json.dumps(app.openapi(), indent=2, sort_keys=True)
    assert snapshot.exists(), "run scripts/update_openapi_snapshot.py once"
    assert snapshot.read_text().strip() == current.strip()
