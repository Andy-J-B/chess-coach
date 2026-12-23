"""Curated opening book and deterministic theory-trainer logic.

Only moves that appear in ``book.json`` are ever played or accepted. There is
no engine or LLM in this module: the opening tree is static, auditable data.
"""

from __future__ import annotations

import json
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import chess

from app.core.chess_utils import color_from_name, fen_key
from app.core.types import Color

Status = Literal["your_move", "complete"]
MoveChooser = Callable[[Sequence["BookMove"]], "BookMove"]


class OpeningNotFound(LookupError):
    """Raised when an opening id is not in the curated book."""


class InvalidOpeningHistory(ValueError):
    """Raised when a move history is not a valid path through the book."""


class IllegalOpeningMove(ValueError):
    """Raised when a submitted move is not legal in the current position."""


class BookDataError(ValueError):
    """Raised when the bundled opening book fails validation."""


@dataclass(frozen=True)
class BookMove:
    uci: str
    san: str


@dataclass(frozen=True)
class OpeningLine:
    name: str
    moves: tuple[str, ...]


@dataclass(frozen=True)
class Edge:
    move: BookMove
    child_key: str


@dataclass(frozen=True)
class PositionNode:
    key: str
    edges: tuple[Edge, ...]
    line_names: frozenset[str]


@dataclass(frozen=True)
class Opening:
    id: str
    eco: str
    name: str
    summary: str
    lines: tuple[OpeningLine, ...]
    nodes: dict[str, PositionNode]
    root_key: str


@dataclass(frozen=True)
class OpeningSummary:
    id: str
    eco: str
    name: str
    summary: str
    line_count: int
    variations: tuple[str, ...]


@dataclass(frozen=True)
class OpeningState:
    opening_id: str
    opening_name: str
    line_name: str
    player_color: Color
    fen: str
    side_to_move: Color
    history_uci: list[str]
    history_san: list[str]
    last_move: BookMove | None
    status: Status


@dataclass(frozen=True)
class MoveOutcome:
    accepted: bool
    feedback: str
    state: OpeningState
    attempted_move: BookMove | None = None


def random_choice(moves: Sequence[BookMove]) -> BookMove:
    """Pick uniformly from the offered book moves. Tests inject their own chooser."""

    return random.choice(list(moves))


def _load_raw_book() -> list[dict[str, Any]]:
    path = Path(__file__).with_name("book.json")
    with path.open(encoding="utf-8") as handle:
        raw = json.load(handle)
    if not isinstance(raw, list):
        raise BookDataError("book.json must contain a list of openings")
    return raw


def _build_opening(raw: dict[str, Any]) -> Opening:
    opening_id = str(raw["id"])
    eco = str(raw["eco"])
    name = str(raw["name"])
    summary = str(raw["summary"])
    raw_lines = raw["lines"]
    if not isinstance(raw_lines, list) or not raw_lines:
        raise BookDataError(f"opening {opening_id!r} must define at least one line")

    lines: list[OpeningLine] = []
    seen_line_names: set[str] = set()
    edge_lookup: dict[tuple[str, str], Edge] = {}
    line_names_by_node: dict[str, set[str]] = {}
    node_keys: set[str] = set()

    initial = chess.Board()
    root_key = fen_key(initial.fen())
    node_keys.add(root_key)

    for raw_line in raw_lines:
        line_name = str(raw_line["name"])
        raw_moves = raw_line["moves"]
        if not isinstance(raw_moves, list) or not raw_moves:
            raise BookDataError(f"{opening_id}/{line_name} has no moves")
        if line_name in seen_line_names:
            raise BookDataError(f"{opening_id} has duplicate line name {line_name!r}")
        seen_line_names.add(line_name)

        board = chess.Board()
        moves: list[str] = []
        current_key = root_key
        line_names_by_node.setdefault(root_key, set()).add(line_name)
        for token in raw_moves:
            if not isinstance(token, str):
                raise BookDataError(f"{opening_id}/{line_name} has a non-string move")
            try:
                move = board.parse_san(token)
            except ValueError as exc:
                raise BookDataError(
                    f"{opening_id}/{line_name}: illegal SAN {token!r} in {board.fen()}"
                ) from exc
            uci = move.uci()
            san = board.san(move)
            board.push(move)
            next_key = fen_key(board.fen())
            node_keys.add(next_key)
            line_names_by_node.setdefault(next_key, set()).add(line_name)

            lookup_key = (current_key, uci)
            existing = edge_lookup.get(lookup_key)
            if existing is not None and existing.child_key != next_key:
                raise BookDataError(
                    f"{opening_id}/{line_name}: move {san} reaches inconsistent positions"
                )
            if existing is None:
                edge_lookup[lookup_key] = Edge(move=BookMove(uci=uci, san=san), child_key=next_key)
            current_key = next_key
            moves.append(san)
        lines.append(OpeningLine(name=line_name, moves=tuple(moves)))

    nodes: dict[str, PositionNode] = {}
    for key in node_keys:
        edges = sorted(
            (edge for (parent_key, _), edge in edge_lookup.items() if parent_key == key),
            key=lambda edge: edge.move.uci,
        )
        nodes[key] = PositionNode(
            key=key,
            edges=tuple(edges),
            line_names=frozenset(line_names_by_node.get(key, set())),
        )

    return Opening(
        id=opening_id,
        eco=eco,
        name=name,
        summary=summary,
        lines=tuple(lines),
        nodes=nodes,
        root_key=root_key,
    )


@lru_cache(maxsize=1)
def load_book() -> dict[str, Opening]:
    """Load, validate and index the curated book. Cached for the process lifetime."""

    book: dict[str, Opening] = {}
    for raw in _load_raw_book():
        opening = _build_opening(raw)
        if opening.id in book:
            raise BookDataError(f"duplicate opening id {opening.id!r}")
        book[opening.id] = opening
    if not book:
        raise BookDataError("book.json is empty")
    return book


def list_openings() -> list[OpeningSummary]:
    return [
        OpeningSummary(
            id=opening.id,
            eco=opening.eco,
            name=opening.name,
            summary=opening.summary,
            line_count=len(opening.lines),
            variations=tuple(line.name for line in opening.lines),
        )
        for opening in load_book().values()
    ]


def get_opening(opening_id: str) -> Opening:
    try:
        return load_book()[opening_id]
    except KeyError as exc:
        raise OpeningNotFound(f"opening {opening_id!r} not found") from exc


def _find_edge(node: PositionNode, uci: str) -> Edge | None:
    return next((edge for edge in node.edges if edge.move.uci == uci), None)


def _replay(
    opening: Opening, history_uci: Sequence[str]
) -> tuple[chess.Board, PositionNode, list[BookMove]]:
    board = chess.Board()
    node = opening.nodes[opening.root_key]
    played: list[BookMove] = []
    for token in history_uci:
        edge = _find_edge(node, token)
        if edge is None:
            raise InvalidOpeningHistory(f"{token!r} is not a book move in this position")
        try:
            move = chess.Move.from_uci(token)
        except ValueError as exc:  # pragma: no cover - book validation prevents this
            raise InvalidOpeningHistory(f"malformed move {token!r}") from exc
        if move not in board.legal_moves:  # pragma: no cover - book validation prevents this
            raise InvalidOpeningHistory(f"illegal history move {token!r}")
        san = board.san(move)
        board.push(move)
        played.append(BookMove(uci=token, san=san))
        node = opening.nodes[edge.child_key]
    return board, node, played


def _select_edge(
    opening: Opening,
    node: PositionNode,
    chooser: MoveChooser,
    avoid_uci: str | None,
) -> Edge | None:
    if not node.edges:
        return None
    continuable = [edge for edge in node.edges if opening.nodes[edge.child_key].edges]
    pool = continuable or list(node.edges)
    if avoid_uci is not None and len(pool) > 1:
        alternative = [edge for edge in pool if edge.move.uci != avoid_uci]
        if alternative:
            pool = alternative
    offered = tuple(edge.move for edge in pool)
    chosen = chooser(offered)
    for edge in pool:
        if edge.move.uci == chosen.uci:
            return edge
    raise ValueError(f"chooser returned {chosen.uci!r}, which was not offered")


def _line_label(opening: Opening, node: PositionNode, is_root: bool) -> str:
    if is_root or len(node.line_names) != 1:
        return opening.name
    variation = next(iter(node.line_names))
    return f"{opening.name}: {variation}"


def _color_name(color: chess.Color) -> Color:
    return "white" if color == chess.WHITE else "black"


def _state(
    opening: Opening,
    player_color: Color,
    board: chess.Board,
    node: PositionNode,
    played: Sequence[BookMove],
    is_root: bool,
) -> OpeningState:
    side_to_move = _color_name(board.turn)
    complete = not node.edges
    status: Status = "your_move" if not complete and side_to_move == player_color else "complete"
    history_uci = [move.uci for move in played]
    history_san = [move.san for move in played]
    return OpeningState(
        opening_id=opening.id,
        opening_name=opening.name,
        line_name=_line_label(opening, node, is_root),
        player_color=player_color,
        fen=board.fen(),
        side_to_move=side_to_move,
        history_uci=history_uci,
        history_san=history_san,
        last_move=played[-1] if played else None,
        status=status,
    )


def _play_edge(
    opening: Opening,
    board: chess.Board,
    played: list[BookMove],
    edge: Edge,
) -> PositionNode:
    move = chess.Move.from_uci(edge.move.uci)
    san = board.san(move)
    board.push(move)
    played.append(BookMove(uci=edge.move.uci, san=san))
    return opening.nodes[edge.child_key]


def start(
    opening_id: str,
    player_color: Color,
    *,
    avoid_uci: str | None = None,
    chooser: MoveChooser | None = None,
) -> OpeningState:
    """Start a fresh run, auto-playing book moves until it is the user's turn."""

    opening = get_opening(opening_id)
    choose = chooser or random_choice
    player_turn = color_from_name(player_color)
    board = chess.Board()
    node = opening.nodes[opening.root_key]
    played: list[BookMove] = []
    avoid = avoid_uci
    while node.edges and board.turn != player_turn:
        edge = _select_edge(opening, node, choose, avoid)
        if edge is None:
            break
        node = _play_edge(opening, board, played, edge)
        avoid = None
    return _state(
        opening,
        player_color,
        board,
        node,
        played,
        is_root=not played,
    )


def play_move(
    opening_id: str,
    player_color: Color,
    history_uci: Sequence[str],
    move_uci: str,
    *,
    avoid_uci: str | None = None,
    chooser: MoveChooser | None = None,
) -> MoveOutcome:
    """Validate one user move against the book and play the coach's reply."""

    opening = get_opening(opening_id)
    choose = chooser or random_choice
    board, node, played = _replay(opening, history_uci)
    if board.turn != color_from_name(player_color):
        raise InvalidOpeningHistory("history is not at the player's turn")
    if not node.edges:
        raise InvalidOpeningHistory("this opening line is already complete")

    try:
        parsed = chess.Move.from_uci(move_uci)
    except ValueError as exc:
        raise IllegalOpeningMove(f"invalid move {move_uci!r}") from exc
    if parsed not in board.legal_moves:
        raise IllegalOpeningMove(f"illegal move {move_uci!r}")
    san = board.san(parsed)

    edge = _find_edge(node, move_uci)
    if edge is None:
        state = _state(
            opening,
            player_color,
            board,
            node,
            played,
            is_root=not played,
        )
        return MoveOutcome(
            accepted=False,
            feedback=f"{san} is not in the {opening.name} book. Try again.",
            state=state,
            attempted_move=BookMove(uci=move_uci, san=san),
        )

    node = _play_edge(opening, board, played, edge)
    if node.edges and board.turn != color_from_name(player_color):
        coach_edge = _select_edge(opening, node, choose, avoid_uci)
        if coach_edge is not None:
            node = _play_edge(opening, board, played, coach_edge)
    state = _state(
        opening,
        player_color,
        board,
        node,
        played,
        is_root=not played,
    )
    return MoveOutcome(
        accepted=True,
        feedback=f"{san} is in the {opening.name} book.",
        state=state,
    )


def allowed_moves(
    opening_id: str,
    player_color: Color,
    history_uci: Sequence[str],
) -> list[BookMove]:
    """Book moves available to the player at this history, in stable order."""

    opening = get_opening(opening_id)
    board, node, _ = _replay(opening, history_uci)
    if board.turn != color_from_name(player_color):
        raise InvalidOpeningHistory("history is not at the player's turn")
    return [edge.move for edge in node.edges]
