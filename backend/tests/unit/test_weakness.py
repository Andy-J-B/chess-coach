"""Weakness aggregation on synthetic analyzed rows (no engine needed)."""

from __future__ import annotations

import chess
from app.db.models import Game, GameStats, Move, MoveTag, User
from app.tagging.weakness import compute_profile, load_profile, recompute_and_persist, run


def _game(db, user: User, uuid: str, **fields) -> Game:
    game = Game(
        user_id=user.id,
        chesscom_uuid=uuid,
        pgn="",
        time_class=fields.pop("time_class", "blitz"),
        time_control="300+0",
        user_color=fields.pop("user_color", "white"),
        user_result=fields.pop("user_result", "loss"),
        ingest_status=fields.pop("ingest_status", "tagged"),
        **fields,
    )
    db.add(game)
    db.flush()
    return game


def _move(db, game: Game, ply: int, win_loss: float, tags: list[tuple[str, str]]) -> Move:
    board = chess.Board()
    # Use arbitrary but valid positions; aggregation only reads metrics and tags.
    move = Move(
        game_id=game.id,
        ply=ply,
        color="white" if ply % 2 == 1 else "black",
        san="e4",
        uci="e2e4",
        fen_before=board.fen(),
        fen_after=board.fen(),
        is_user_move=(ply % 2 == 1) == (game.user_color == "white"),
        win_loss=win_loss,
        classification="mistake",
    )
    db.add(move)
    db.flush()
    for tag, role in tags:
        db.add(MoveTag(move_id=move.id, tag=tag, role=role, details={}))
    db.flush()
    return move


def test_tactic_item_counts_and_worst_examples(db, user) -> None:
    game = _game(db, user, "weak-tactics")
    moves = [
        _move(db, game, 1, 10.0, [("fork", "missed_opportunity")]),
        _move(db, game, 3, 30.0, [("fork", "missed_opportunity")]),
        _move(db, game, 5, 20.0, [("fork", "missed_opportunity")]),
        _move(db, game, 7, 0.0, []),
    ]

    items = compute_profile(db, user.id)
    by_key = {item.key: item for item in items}
    item = by_key["tag:missed_fork"]
    assert item.category == "tactic"
    assert item.occurrences == 3
    assert item.sample_size == 4
    assert item.rate == 0.75
    assert item.avg_win_loss == 20.0
    assert item.severity == 15.0
    # Worst (highest win loss) first.
    assert item.example_move_ids[0] == moves[1].id
    assert item.low_confidence is False


def test_low_confidence_flag_below_minimum(db, user) -> None:
    game = _game(db, user, "weak-low")
    _move(db, game, 1, 10.0, [("fork", "missed_opportunity")])
    _move(db, game, 3, 10.0, [("fork", "missed_opportunity")])

    items = compute_profile(db, user.id)
    item = next(i for i in items if i.key == "tag:missed_fork")
    assert item.occurrences == 2
    assert item.low_confidence is True


def test_scope_filters_by_time_class(db, user) -> None:
    blitz = _game(db, user, "weak-blitz", time_class="blitz")
    rapid = _game(db, user, "weak-rapid", time_class="rapid")
    _move(db, blitz, 1, 10.0, [("fork", "missed_opportunity")])
    _move(db, rapid, 1, 10.0, [("fork", "missed_opportunity")])

    rapid_items = compute_profile(db, user.id, scope="rapid")
    assert rapid_items and rapid_items[0].sample_size == 1
    blitz_items = compute_profile(db, user.id, scope="blitz")
    assert blitz_items and blitz_items[0].sample_size == 1


def test_time_and_conversion_items(db, user) -> None:
    game = _game(db, user, "weak-context", user_result="draw")
    db.add(GameStats(game_id=game.id, time_trouble_entered_ply=20, endgame_type="rook"))
    db.flush()
    _move(db, game, 1, 15.0, [("time_trouble", "context")])
    _move(db, game, 3, 25.0, [("lost_won_position", "context")])
    _move(db, game, 5, 30.0, [("failed_conversion", "context")])

    items = compute_profile(db, user.id)
    keys = {item.key for item in items}
    assert "time:trouble" in keys
    assert "conversion:lost_won" in keys
    assert "endgame:rook" in keys


def test_persist_and_load_profile(db, user) -> None:
    game = _game(db, user, "weak-persist")
    _move(db, game, 1, 10.0, [("fork", "missed_opportunity")])

    run(db, user.id, [game.id])
    loaded = load_profile(db, user.id, "all")
    assert loaded and loaded[0].key == "tag:missed_fork"

    items = recompute_and_persist(db, user.id)
    assert items


def test_qg_position_helpers_do_not_crash(db, user) -> None:
    _game(db, user, "weak-empty")
    assert compute_profile(db, user.id) == []
