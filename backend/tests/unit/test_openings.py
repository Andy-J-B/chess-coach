from __future__ import annotations

from collections.abc import Sequence

import chess
import pytest
from app.core.chess_utils import fen_key
from app.openings.book import (
    BookMove,
    IllegalOpeningMove,
    InvalidOpeningHistory,
    OpeningNotFound,
    allowed_moves,
    get_opening,
    list_openings,
    load_book,
    play_move,
    start,
)


def _first(moves: Sequence[BookMove]) -> BookMove:
    return moves[0]


def test_curated_book_is_valid_and_supports_both_colors() -> None:
    summaries = list_openings()
    assert len(summaries) >= 10
    assert len({summary.id for summary in summaries}) == len(summaries)

    for summary in summaries:
        assert len(summary.variations) == summary.line_count >= 2
        for color in ("white", "black"):
            state = start(summary.id, color, chooser=_first)
            assert state.opening_id == summary.id
            assert state.player_color == color
            assert state.status == "your_move"
            board = chess.Board()
            for uci in state.history_uci:
                move = chess.Move.from_uci(uci)
                assert move in board.legal_moves
                board.push(move)
            if color == "black":
                assert len(state.history_uci) == 1
            else:
                assert state.history_uci == []
            assert allowed_moves(summary.id, color, state.history_uci)


def test_every_opening_lets_the_coach_vary_for_both_sides() -> None:
    for opening in load_book().values():
        coach_branches: dict[str, int] = {"w": 0, "b": 0}
        for node in opening.nodes.values():
            continuable = [edge for edge in node.edges if opening.nodes[edge.child_key].edges]
            pool = continuable or list(node.edges)
            if len(pool) > 1:
                turn = fen_key(node.key).split()[1]
                coach_branches[turn] += 1
        assert coach_branches["w"] > 0, f"{opening.id} has no White branch for the coach"
        assert coach_branches["b"] > 0, f"{opening.id} has no Black branch for the coach"


def test_start_auto_plays_coach_moves_until_the_users_turn() -> None:
    as_black = start("caro-kann", "black", chooser=_first)
    assert as_black.history_uci == ["e2e4"]
    assert as_black.history_san == ["e4"]
    assert as_black.side_to_move == "black"
    assert as_black.last_move is not None
    assert as_black.last_move.san == "e4"

    as_white = start("caro-kann", "white", chooser=_first)
    assert as_white.history_uci == []
    assert as_white.last_move is None
    assert as_white.side_to_move == "white"
    assert as_white.status == "your_move"


def test_accepted_book_move_plays_the_coach_reply() -> None:
    state = start("caro-kann", "black", chooser=_first)
    outcome = play_move(
        "caro-kann",
        "black",
        state.history_uci,
        "c7c6",
        chooser=_first,
    )
    assert outcome.accepted is True
    assert outcome.attempted_move is None
    assert outcome.feedback == "c6 is in the Caro-Kann Defense book."
    played = outcome.state
    assert played.history_uci == ["e2e4", "c7c6", "d2d4"]
    assert played.history_san == ["e4", "c6", "d4"]
    assert played.last_move is not None
    assert played.last_move.san == "d4"
    assert played.side_to_move == "black"
    assert played.status == "your_move"
    assert [move.uci for move in allowed_moves("caro-kann", "black", played.history_uci)] == [
        "d7d5"
    ]


def test_any_book_continuation_is_accepted_for_the_user() -> None:
    history = ["e2e4", "c7c6", "d2d4", "d7d5"]
    choices = allowed_moves("caro-kann", "white", history)
    assert {move.san for move in choices} >= {"Nc3", "c4", "exd5", "e5"}
    for choice in choices:
        outcome = play_move(
            "caro-kann",
            "white",
            history,
            choice.uci,
            chooser=_first,
        )
        assert outcome.accepted is True
        assert outcome.state.history_uci[:5] == [*history, choice.uci]


def test_non_book_move_is_rejected_without_changing_the_position() -> None:
    state = start("caro-kann", "black", chooser=_first)
    outcome = play_move(
        "caro-kann",
        "black",
        state.history_uci,
        "e7e5",
        chooser=_first,
    )
    assert outcome.accepted is False
    assert outcome.feedback == "e5 is not in the Caro-Kann Defense book. Try again."
    assert outcome.attempted_move is not None
    assert outcome.attempted_move.san == "e5"
    assert outcome.state.history_uci == state.history_uci
    assert outcome.state.fen == state.fen
    assert outcome.state.status == "your_move"


def test_avoid_uci_picks_a_different_reply_only_when_one_exists() -> None:
    state = start("caro-kann", "black", chooser=_first)
    repeated_start = start(
        "caro-kann",
        "black",
        avoid_uci="e2e4",
        chooser=_first,
    )
    assert repeated_start.history_uci == state.history_uci == ["e2e4"]

    without_avoid = play_move(
        "caro-kann",
        "black",
        state.history_uci,
        "c7c6",
        chooser=_first,
    )
    assert without_avoid.state.last_move is not None
    assert without_avoid.state.last_move.san == "d4"

    with_avoid = play_move(
        "caro-kann",
        "black",
        state.history_uci,
        "c7c6",
        avoid_uci="d2d4",
        chooser=_first,
    )
    assert with_avoid.state.last_move is not None
    assert with_avoid.state.last_move.san == "Nf3"
    assert with_avoid.state.history_san == ["e4", "c6", "Nf3"]


def test_replaying_a_line_reaches_completion_and_names_the_variation() -> None:
    state = start("caro-kann", "white", chooser=_first)
    for _ in range(20):
        if state.status == "complete":
            break
        choices = allowed_moves("caro-kann", "white", state.history_uci)
        assert choices
        outcome = play_move(
            "caro-kann",
            "white",
            state.history_uci,
            choices[0].uci,
            chooser=_first,
        )
        assert outcome.accepted is True
        state = outcome.state
    assert state.status == "complete"
    assert state.history_san[-1] == "Ngf6"
    assert ":" in state.line_name
    assert "Classical Variation" in state.line_name


def test_illegal_moves_and_bad_histories_raise_typed_errors() -> None:
    state = start("caro-kann", "black", chooser=_first)

    with pytest.raises(InvalidOpeningHistory, match="not at the player's turn"):
        play_move("caro-kann", "black", [], "c7c6")
    with pytest.raises(InvalidOpeningHistory, match="not a book move"):
        play_move("caro-kann", "black", ["e2e5"], "c7c6")
    with pytest.raises(IllegalOpeningMove, match="illegal move"):
        play_move("caro-kann", "black", state.history_uci, "e2e4")
    with pytest.raises(IllegalOpeningMove, match="invalid move"):
        play_move("caro-kann", "black", state.history_uci, "not-a-move")
    with pytest.raises(OpeningNotFound):
        get_opening("does-not-exist")
    with pytest.raises(InvalidOpeningHistory):
        allowed_moves("caro-kann", "black", [])


def test_completed_line_rejects_further_moves() -> None:
    state = start("caro-kann", "white", chooser=_first)
    while state.status != "complete":
        choices = allowed_moves("caro-kann", "white", state.history_uci)
        state = play_move(
            "caro-kann",
            "white",
            state.history_uci,
            choices[0].uci,
            chooser=_first,
        ).state

    with pytest.raises(InvalidOpeningHistory, match="already complete"):
        play_move("caro-kann", "white", state.history_uci, "a2a3")


def test_hint_lists_only_book_moves_for_the_player() -> None:
    choices = allowed_moves("caro-kann", "black", ["e2e4"])
    assert [(move.uci, move.san) for move in choices] == [("c7c6", "c6")]

    no_choices = allowed_moves("caro-kann", "white", ["e2e4", "c7c6", "d2d4", "d7d5"])
    assert len(no_choices) >= 2
    board = chess.Board()
    for uci in ["e2e4", "c7c6", "d2d4", "d7d5"]:
        board.push(chess.Move.from_uci(uci))
    for move in no_choices:
        assert chess.Move.from_uci(move.uci) in board.legal_moves
