from __future__ import annotations

import chess
import pytest
from app.core.chess_utils import fen_key
from app.core.types import EngineLine, EvalScore, WeaknessItem
from app.db.models import Game, Move, MoveTag, Scenario
from app.scenarios.generator import generate
from app.scenarios.srs import queue
from app.scenarios.validator import evaluate_attempt
from app.tagging.weakness import persist_profile
from sqlalchemy import select

START = chess.Board().fen()


class FakeCache:
    def __init__(self, lines: dict[str, list[EngineLine]]) -> None:
        self.lines = lines

    def get_or_compute(
        self, fens: list[str], depth: int | None = None
    ) -> dict[str, list[EngineLine]]:
        return {fen_key(fen): self.lines.get(fen_key(fen), []) for fen in fens}


def _line(rank: int, cp: int, *pv: str) -> EngineLine:
    return EngineLine(rank=rank, score=EvalScore(cp=cp), pv_uci=list(pv))


def _cache() -> FakeCache:
    return FakeCache(
        {
            fen_key(START): [
                _line(0, 20, "e2e4", "e7e5"),
                _line(1, 0, "d2d4", "d7d5"),
                _line(2, -300, "a2a3", "e7e5"),
            ]
        }
    )


def _add_move(db, game: Game, *, ply: int = 1, **overrides) -> Move:
    values = {
        "game_id": game.id,
        "ply": ply,
        "color": "white",
        "san": "e4",
        "uci": "e2e4",
        "fen_before": START,
        "fen_after": START,
        "eval_before_cp": 0,
        "eval_after_cp": -250,
        "second_best_cp": None,
        "win_before": 50.0,
        "win_after": 15.0,
        "win_loss": 35.0,
        "accuracy": 20.0,
        "classification": "blunder",
        "phase": "opening",
        "time_spent_ms": 1000,
        "is_user_move": True,
    }
    values.update(overrides)
    move = Move(**values)
    db.add(move)
    db.flush()
    return move


def _seed_game(db, user, *, suffix: str = "g1") -> Game:
    game = Game(
        user_id=user.id,
        chesscom_uuid=f"scenario-{suffix}",
        pgn="1. e4 e5",
        time_class="blitz",
        time_control="180+2",
        rated=True,
        rules="chess",
        user_color="white",
        white_username="testuser",
        black_username="opponent",
        white_rating=1500,
        black_rating=1500,
        user_result="loss",
        termination="checkmate",
    )
    db.add(game)
    db.flush()
    return game


@pytest.mark.integration
def test_generate_creates_validated_deduplicated_scenarios(db, user):
    game = _seed_game(db, user)
    _add_move(db, game)

    created = generate(db, user.id, count=5, engine=None, cache=_cache())

    assert len(created) == 1
    scenario = created[0]
    assert scenario.scenario_type == "blunder_fix"
    assert scenario.goal == "find_best_move"
    assert scenario.accepted_moves == ["e2e4", "d2d4"]
    assert scenario.solution_pv_uci == ["e2e4", "e7e5"]
    assert scenario.difficulty >= 1
    assert scenario.hint["level1"]

    again = generate(db, user.id, count=5, engine=None, cache=_cache())
    assert again == []
    assert db.scalar(select(Scenario).where(Scenario.user_id == user.id)) is not None


@pytest.mark.integration
def test_generate_skips_positions_the_engine_rejects(db, user):
    game = _seed_game(db, user)
    _add_move(db, game, win_after=49.0, win_loss=1.0)
    # Best move only gains 1 win%, so there is no teachable lesson.
    cache = FakeCache({fen_key(START): [_line(0, 50, "e2e4")]})
    assert generate(db, user.id, count=5, engine=None, cache=cache) == []


@pytest.mark.integration
def test_generate_closes_the_engine_pool_it_creates(db, user, monkeypatch):
    from app.scenarios import generator as generator_module

    game = _seed_game(db, user, suffix="owned-pool")
    _add_move(db, game)

    class FakePool:
        def __init__(self) -> None:
            self.closed = False

        def close(self) -> None:
            self.closed = True

    pool = FakePool()
    monkeypatch.setattr(generator_module, "EnginePool", lambda: pool)
    monkeypatch.setattr(generator_module, "EvalCache", lambda *args, **kwargs: _cache())

    created = generate(db, user.id, count=1)

    assert len(created) == 1
    assert pool.closed is True


@pytest.mark.integration
def test_generate_leaves_a_supplied_engine_open(db, user, monkeypatch):
    from app.scenarios import generator as generator_module

    game = _seed_game(db, user, suffix="borrowed-pool")
    _add_move(db, game)

    class FakePool:
        def __init__(self) -> None:
            self.closed = False

        def close(self) -> None:
            self.closed = True

    pool = FakePool()
    monkeypatch.setattr(generator_module, "EvalCache", lambda *args, **kwargs: _cache())

    created = generate(db, user.id, count=1, engine=pool)

    assert len(created) == 1
    assert pool.closed is False


@pytest.mark.integration
def test_generate_respects_focus_tags(db, user):
    game = _seed_game(db, user)
    _add_move(db, game)

    assert generate(db, user.id, count=5, focus_tags=["fork"], engine=None, cache=_cache()) == []
    assert generate(db, user.id, count=5, focus_tags=["blunder"], engine=None, cache=_cache()) == []


@pytest.mark.integration
def test_generate_focus_key_tailors_to_opening_theory(db, user):
    game = _seed_game(db, user)
    _add_move(db, game, ply=1, win_loss=40.0)
    _add_move(
        db,
        game,
        ply=2,
        classification="good",
        win_after=30.0,
        win_loss=5.0,
        tags=[
            MoveTag(
                tag="opening_deviation",
                role="context",
                details={"eco": "B12", "opening": "Caro-Kann Defense"},
            )
        ],
    )

    created = generate(
        db,
        user.id,
        count=5,
        focus_key="opening:B12:white",
        engine=None,
        cache=_cache(),
    )

    assert [row.scenario_type for row in created] == ["opening_repair"]
    assert "B12" in created[0].theme_tags
    assert "Caro-Kann Defense" in created[0].hint["level1"]


@pytest.mark.integration
def test_queue_prioritizes_opening_weakness_not_just_tactic_tags(db, user):
    game = _seed_game(db, user)
    _add_move(db, game, ply=1, win_loss=40.0)
    _add_move(
        db,
        game,
        ply=2,
        tags=[
            MoveTag(
                tag="opening_deviation",
                role="context",
                details={"eco": "B12", "opening": "Caro-Kann Defense"},
            )
        ],
    )
    opening = _scenario(
        db,
        user,
        solution=["e2e4"],
        accepted=["e2e4"],
        scenario_type="opening_repair",
        theme_tags=("opening_deviation", "B12"),
    )
    tactic = _scenario(db, user, solution=["d2d4"], accepted=["d2d4"])
    persist_profile(
        db,
        user.id,
        "all",
        [
            WeaknessItem(
                key="opening:B12:white",
                category="opening",
                label="Caro-Kann as white: 2/3 games leave theory",
                occurrences=2,
                sample_size=3,
                rate=0.67,
                avg_win_loss=9.0,
                severity=9.0,
            ),
            WeaknessItem(
                key="tag:missed_fork",
                category="tactic",
                label="Missed forks",
                occurrences=2,
                sample_size=20,
                rate=0.1,
                avg_win_loss=20.0,
                severity=5.0,
            ),
        ],
        100,
    )

    rows = queue(db, user.id, limit=10)

    assert [row.id for row in rows] == [opening.id, tactic.id]


@pytest.mark.integration
def test_queue_puts_never_attempted_scenarios_before_due_ones(db, user):
    game = _seed_game(db, user)
    _add_move(db, game)
    created = generate(db, user.id, count=1, engine=None, cache=_cache())
    assert created

    rows = queue(db, user.id, limit=10)
    assert [row.id for row in rows] == [created[0].id]


def _scenario(
    db,
    user,
    *,
    solution,
    accepted,
    fen=START,
    scenario_type="blunder_fix",
    theme_tags=("fork",),
) -> Scenario:
    row = Scenario(
        user_id=user.id,
        fen=fen,
        fen_key=fen_key(fen),
        side_to_move="white",
        scenario_type=scenario_type,
        goal="find_best_move",
        accepted_moves=list(accepted),
        solution_pv_uci=list(solution),
        theme_tags=list(theme_tags),
        difficulty=2,
        hint={"level1": "Look for a fork."},
    )
    db.add(row)
    db.flush()
    return row


@pytest.mark.integration
def test_evaluate_attempt_plays_opponent_replies_and_tracks_done(db, user):
    row = _scenario(
        db,
        user,
        solution=["e2e4", "e7e5", "g1f3"],
        accepted=["e2e4", "d2d4"],
    )

    first = evaluate_attempt(db, row, ["e2e4"], time_ms=2000, reveal=False)
    assert first.correct is True
    assert first.done is False
    assert first.next_opponent_move == "e7e5"
    assert first.solution_pv is None
    assert first.box == 2

    done = evaluate_attempt(db, row, ["e2e4", "g1f3"], time_ms=3000, reveal=False)
    assert done.correct is True
    assert done.done is True
    assert done.solution_pv == ["e2e4", "e7e5", "g1f3"]
    assert done.box == 2


@pytest.mark.integration
def test_evaluate_attempt_accepts_alternative_first_moves(db, user):
    row = _scenario(db, user, solution=["e2e4", "e7e5"], accepted=["e2e4", "d2d4"])

    result = evaluate_attempt(db, row, ["d2d4"], time_ms=1000, reveal=False)

    assert result.correct is True
    assert result.done is True
    assert result.feedback.startswith("Solved")


@pytest.mark.integration
def test_evaluate_attempt_rejects_wrong_and_reveals_solution(db, user):
    row = _scenario(db, user, solution=["e2e4", "e7e5"], accepted=["e2e4"])

    wrong = evaluate_attempt(db, row, ["a2a3"], time_ms=1000, reveal=False)
    assert wrong.correct is False
    assert wrong.solution_pv is None
    assert "a3" in wrong.feedback
    assert "top moves" in wrong.feedback

    revealed = evaluate_attempt(db, row, [], time_ms=None, reveal=True)
    assert revealed.correct is False
    assert revealed.done is True
    assert revealed.solution_pv == ["e2e4", "e7e5"]


@pytest.mark.integration
def test_feedback_names_the_failing_continuation_not_the_correct_first_move(db, user):
    row = _scenario(
        db,
        user,
        solution=["e2e4", "e7e5", "g1f3"],
        accepted=["e2e4"],
    )

    result = evaluate_attempt(db, row, ["e2e4", "a2a3"], time_ms=2000, reveal=False)

    assert result.correct is False
    assert "a3" in result.feedback
    assert "main line" in result.feedback
    # The correct first move must not be blamed for the later mistake.
    assert "e4" not in result.feedback


@pytest.mark.integration
@pytest.mark.engine
def test_generate_with_real_engine_creates_legal_scenarios(db, user):
    import shutil
    from pathlib import Path

    from app.analysis.engine_pool import EnginePool
    from app.core.config import settings

    if not (shutil.which(settings.stockfish_path) or Path(settings.stockfish_path).exists()):
        pytest.skip("Stockfish not installed")

    fen = "4k3/8/8/8/8/8/4q3/4K2R w K - 0 1"
    game = _seed_game(db, user, suffix="engine")
    move = _add_move(db, game, fen_before=fen, uci="h1h2", san="Rh2", win_after=20.0)
    assert move.id is not None

    engine = EnginePool()
    try:
        created = generate(db, user.id, count=1, engine=engine)
    finally:
        engine.close()

    assert len(created) >= 1
    scenario = created[0]
    board = chess.Board(scenario.fen)
    for uci in scenario.accepted_moves:
        assert chess.Move.from_uci(uci) in board.legal_moves
    replay = chess.Board(scenario.fen)
    for uci in scenario.solution_pv_uci:
        replay.push(chess.Move.from_uci(uci))
