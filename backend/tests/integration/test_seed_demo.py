from __future__ import annotations

import chess
import pytest
from app.core.types import EngineLine, EvalScore
from app.db.models import Game, Move, Scenario
from scripts.seed_demo import seed
from sqlalchemy import select

pytestmark = pytest.mark.integration


class FakeEngine:
    version = "fake-stockfish"

    def __init__(self) -> None:
        self.calls = 0
        self.chosen: dict[str, str] = {}

    def analyse(self, fen: str, depth: int, multipv: int) -> list[EngineLine]:
        self.calls += 1
        assert multipv == 3
        board = chess.Board(fen)
        move = max(board.legal_moves, key=lambda item: item.uci())
        self.chosen[fen] = move.uci()
        return [EngineLine(rank=1, score=EvalScore(cp=25), pv_uci=[move.uci()])]


def test_seed_demo_scenarios_have_legal_solutions_and_hints(db):
    user = seed(db, username="seed-demo-test", use_engine=False)
    scenarios = list(db.scalars(select(Scenario).where(Scenario.user_id == user.id)))
    assert scenarios

    for row in scenarios:
        board = chess.Board(row.fen)
        assert row.accepted_moves
        for uci in row.accepted_moves:
            assert chess.Move.from_uci(uci) in board.legal_moves

        replay = board.copy()
        assert row.solution_pv_uci
        for uci in row.solution_pv_uci:
            move = chess.Move.from_uci(uci)
            assert move in replay.legal_moves
            replay.push(move)

        best = chess.Move.from_uci(row.solution_pv_uci[0])
        piece = board.piece_at(best.from_square)
        assert piece is not None
        assert row.hint["level2"] == (
            f"Move the {chess.piece_name(piece.piece_type)} from "
            f"{chess.square_name(best.from_square)}."
        )
        assert row.hint["level1"]


def test_seed_demo_best_moves_are_legal_in_the_source_position(db):
    user = seed(db, username="seed-demo-moves", use_engine=False)
    moves = db.scalars(
        select(Move)
        .join(Game, Move.game_id == Game.id)
        .where(Game.user_id == user.id, Move.best_uci.is_not(None))
    )
    checked = 0
    for move in moves:
        if move.classification not in {"blunder", "mistake"}:
            continue
        board = chess.Board(move.fen_before)
        assert chess.Move.from_uci(move.best_uci) in board.legal_moves
        checked += 1
    assert checked > 0


def test_seed_demo_uses_engine_lines_for_solutions_hints_and_source_moves(db):
    engine = FakeEngine()
    user = seed(db, username="seed-demo-engine", engine=engine)
    scenarios = list(db.scalars(select(Scenario).where(Scenario.user_id == user.id)))
    assert scenarios
    assert engine.calls > 0

    for row in scenarios:
        assert row.solution_pv_uci == [engine.chosen[row.fen]]
        board = chess.Board(row.fen)
        best = chess.Move.from_uci(engine.chosen[row.fen])
        piece = board.piece_at(best.from_square)
        assert piece is not None
        assert row.hint["level2"] == (
            f"Move the {chess.piece_name(piece.piece_type)} from "
            f"{chess.square_name(best.from_square)}."
        )
        source = db.scalar(
            select(Move).where(Move.game_id == row.source_game_id, Move.ply == row.source_ply)
        )
        assert source is not None
        assert source.best_uci == engine.chosen[row.fen]
        assert source.best_pv_uci == row.solution_pv_uci
