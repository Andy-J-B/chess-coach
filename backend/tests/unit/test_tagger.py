"""Deterministic tagging tests using pre-analyzed move rows (no Stockfish)."""

from __future__ import annotations

import chess
from app.db.models import Game, GameStats, Move, MoveTag
from app.tagging.tagger import tag_game
from sqlalchemy import func, select


def _add_move(
    db,
    game: Game,
    ply: int,
    fen_before: str,
    uci: str,
    **fields,
) -> Move:
    board = chess.Board(fen_before)
    move = chess.Move.from_uci(uci)
    assert move in board.legal_moves
    san = board.san(move)
    board.push(move)
    color = "white" if ply % 2 == 1 else "black"
    row = Move(
        game_id=game.id,
        ply=ply,
        color=color,
        san=san,
        uci=uci,
        fen_before=fen_before,
        fen_after=board.fen(),
        is_user_move=color == game.user_color,
        **fields,
    )
    db.add(row)
    db.flush()
    return row


def _tags(db, move: Move) -> set[tuple[str, str]]:
    return {
        (tag.tag, tag.role) for tag in db.scalars(select(MoveTag).where(MoveTag.move_id == move.id))
    }


def test_hung_piece_and_allowed_tactic_on_queen_blunder(db, user) -> None:
    game = Game(
        user_id=user.id,
        chesscom_uuid="tag-hung",
        pgn="",
        time_class="blitz",
        time_control="300+0",
        user_color="white",
        user_result="loss",
        ingest_status="analyzed",
    )
    db.add(game)
    db.flush()
    start = "4k3/8/8/6nQ/8/8/8/4K3 w - - 0 1"
    blunder = _add_move(
        db,
        game,
        1,
        start,
        "h5f3",
        classification="blunder",
        win_loss=45.0,
        eval_before_cp=100,
        eval_after_cp=-800,
        best_uci="h5h4",
        best_pv_uci=["h5h4"],
        phase="middlegame",
    )
    # The opponent's engine line from the resulting position starts with Nxf3.
    _add_move(
        db,
        game,
        2,
        blunder.fen_after,
        "g5f3",
        classification="best",
        best_uci="g5f3",
        best_pv_uci=["g5f3"],
        eval_before_cp=-800,
        eval_after_cp=-800,
        phase="middlegame",
    )

    tag_game(db, game.id)

    tags = _tags(db, blunder)
    assert ("hung_piece", "mistake_cause") in tags
    assert ("hanging_piece", "mistake_cause") in tags
    assert ("capture_free_material", "mistake_cause") in tags
    assert ("allowed_tactic", "mistake_cause") in tags
    assert game.ingest_status == "tagged"


def test_missed_fork_is_tagged_as_missed_opportunity(db, user) -> None:
    game = Game(
        user_id=user.id,
        chesscom_uuid="tag-fork",
        pgn="",
        time_class="blitz",
        time_control="300+0",
        user_color="white",
        user_result="loss",
        ingest_status="analyzed",
    )
    db.add(game)
    db.flush()
    start = "r3k3/8/4N3/8/8/8/8/4K3 w - - 0 1"
    missed = _add_move(
        db,
        game,
        1,
        start,
        "e6c5",
        classification="mistake",
        win_loss=30.0,
        eval_before_cp=0,
        eval_after_cp=-300,
        eval_before_mate=None,
        eval_after_mate=None,
        best_uci="e6c7",
        best_pv_uci=["e6c7"],
        phase="middlegame",
    )

    tag_game(db, game.id)

    tags = _tags(db, missed)
    assert ("fork", "missed_opportunity") in tags
    assert ("missed_tactic", "missed_opportunity") in tags


def test_tagging_is_idempotent(db, user) -> None:
    game = Game(
        user_id=user.id,
        chesscom_uuid="tag-idempotent",
        pgn="",
        time_class="blitz",
        time_control="300+0",
        user_color="white",
        user_result="loss",
        ingest_status="analyzed",
    )
    db.add(game)
    db.flush()
    _add_move(
        db,
        game,
        1,
        "r3k3/8/4N3/8/8/8/8/4K3 w - - 0 1",
        "e6c5",
        classification="mistake",
        win_loss=30.0,
        eval_before_cp=0,
        eval_after_cp=-300,
        best_uci="e6c7",
        best_pv_uci=["e6c7"],
        phase="middlegame",
    )

    tag_game(db, game.id)
    first = db.scalar(select(func.count()).select_from(MoveTag))
    tag_game(db, game.id)
    second = db.scalar(select(func.count()).select_from(MoveTag))

    assert first == second


def test_time_trouble_and_conversion_tags(db, user) -> None:
    game = Game(
        user_id=user.id,
        chesscom_uuid="tag-context",
        pgn="",
        time_class="blitz",
        time_control="180+2",
        user_color="white",
        user_result="draw",
        ingest_status="analyzed",
    )
    db.add(game)
    db.flush()
    db.add(GameStats(game_id=game.id))
    db.flush()

    low_clock = _add_move(
        db,
        game,
        1,
        "4k3/8/8/8/8/8/8/4K2Q w - - 0 1",
        "h1h2",
        classification="good",
        clock_ms_after=20_000,
        eval_before_cp=400,
        eval_after_cp=50,
        eval_before_mate=None,
        eval_after_mate=None,
        phase="middlegame",
    )
    converted = _add_move(
        db,
        game,
        3,
        "4k3/8/8/8/8/8/6Q1/4K3 w - - 0 1",
        "g2g3",
        classification="good",
        eval_before_cp=250,
        eval_after_cp=200,
        eval_before_mate=None,
        eval_after_mate=None,
        phase="endgame",
    )
    held = _add_move(
        db,
        game,
        5,
        "4k3/8/8/8/8/8/6Q1/4K3 w - - 0 1",
        "g2g4",
        classification="mistake",
        eval_before_cp=-20,
        eval_after_cp=-400,
        eval_before_mate=None,
        eval_after_mate=None,
        phase="middlegame",
    )

    tag_game(db, game.id)

    assert ("time_trouble", "context") in _tags(db, low_clock)
    assert ("lost_won_position", "context") in _tags(db, low_clock)
    assert ("failed_conversion", "context") in _tags(db, converted)
    assert ("failed_to_hold", "context") in _tags(db, held)
    stats = db.get(GameStats, game.id)
    assert stats is not None and stats.time_trouble_entered_ply == 1
