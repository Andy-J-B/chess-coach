from __future__ import annotations

import chess
import pytest
from app.db.models import Game, Move, Scenario
from scripts.seed_demo import seed
from sqlalchemy import select

pytestmark = pytest.mark.integration


def test_seed_demo_scenarios_have_legal_solutions_and_hints(db):
    user = seed(db, username="seed-demo-test")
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
    user = seed(db, username="seed-demo-moves")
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
