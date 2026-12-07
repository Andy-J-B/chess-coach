"""PGN replay and clock parsing (docs/01 §2)."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime

import chess
import chess.pgn

from app.core.chess_utils import fen_key  # noqa: F401  (re-exported convenience)
from app.core.errors import ValidationFailed
from app.ingestion.chesscom_client import ChessComGame

CLK_RE = re.compile(r"\[%clk\s+(\d+):(\d+):(\d+(?:\.\d+)?)\]")
TIME_CONTROL_RE = re.compile(r"^(\d+)(?:\+(\d+))?$")
MIN_ANALYZABLE_PLIES = 6

WIN_RESULTS = {"win"}
LOSS_RESULTS = {
    "checkmated",
    "resigned",
    "timeout",
    "abandoned",
    "kingofthehill",
    "threecheck",
    "bughouse",
    "timevsinsufficient",
}
DRAW_RESULTS = {
    "agreed",
    "repetition",
    "stalemate",
    "insufficient",
    "50move",
    "draw",
}


class SkipGame(Exception):
    """Raised when a game is intentionally not ingested."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


@dataclass
class ParsedMove:
    ply: int
    color: str
    san: str
    uci: str
    fen_before: str
    fen_after: str
    clock_ms_after: int | None = None
    time_spent_ms: int | None = None


@dataclass
class ParsedGame:
    chesscom_uuid: str
    url: str | None
    pgn: str
    time_control: str | None
    time_class: str | None
    rated: bool
    rules: str | None
    end_time: datetime | None
    user_color: str
    white_username: str | None
    black_username: str | None
    white_rating: int | None
    black_rating: int | None
    result_white: str | None
    result_black: str | None
    user_result: str
    termination: str | None
    eco: str | None
    opening_name: str | None
    moves: list[ParsedMove] = field(default_factory=list)


def parse_game(game: ChessComGame, username: str) -> ParsedGame:
    """Parse a PubAPI game into DB-ready values. Raises `SkipGame` for variants."""

    if (game.rules or "chess").lower() != "chess":
        raise SkipGame(f"unsupported_rules:{game.rules}")
    if game.initial_setup and game.initial_setup != chess.STARTING_FEN:
        raise SkipGame("custom_start_position")
    if game.fen and game.initial_setup is None and game.fen != chess.STARTING_FEN:
        # Defensive: some API payloads only expose the current position.
        raise SkipGame("custom_start_position")
    if not game.pgn:
        raise SkipGame("missing_pgn")

    try:
        pgn_game = chess.pgn.read_game(io.StringIO(game.pgn))
    except Exception as exc:  # pragma: no cover - python-chess is tolerant
        raise SkipGame(f"pgn_parse_error:{exc}") from exc
    if pgn_game is None or pgn_game.errors:
        raise SkipGame("pgn_parse_error")

    headers = pgn_game.headers
    user_lower = username.strip().lower()
    white_name = game.white.username or headers.get("White")
    black_name = game.black.username or headers.get("Black")
    if (white_name or "").lower() == user_lower:
        user_color = "white"
    elif (black_name or "").lower() == user_lower:
        user_color = "black"
    else:
        raise ValidationFailed(f"User {username!r} is neither player in game {game.uuid}")

    result_white = game.white.result or headers.get("Result")
    result_black = game.black.result or headers.get("Result")
    user_result = _user_result(result_white if user_color == "white" else result_black)

    base_ms, inc_ms = _time_control_ms(game.time_control)
    daily = (game.time_class or "").lower() == "daily" or inc_ms is None
    if daily:
        base_ms, inc_ms = None, None

    moves: list[ParsedMove] = []
    board = pgn_game.board()
    previous_clock: dict[str, int | None] = {"white": base_ms, "black": base_ms}
    for ply, node in enumerate(pgn_game.mainline(), start=1):
        move = node.move
        if move is None:
            break
        color = "white" if board.turn == chess.WHITE else "black"
        before = board.fen()
        san = board.san(move)
        uci = move.uci()
        board.push(move)
        after = board.fen()

        clock_after = _parse_clock(node.comment)
        time_spent: int | None = None
        if clock_after is not None and not daily:
            prev = previous_clock.get(color)
            if prev is not None:
                spent = prev - clock_after + (inc_ms or 0)
                time_spent = max(0, spent)
            previous_clock[color] = clock_after

        moves.append(
            ParsedMove(
                ply=ply,
                color=color,
                san=san,
                uci=uci,
                fen_before=before,
                fen_after=after,
                clock_ms_after=clock_after,
                time_spent_ms=time_spent,
            )
        )

    end_time = datetime.fromtimestamp(game.end_time, tz=UTC) if game.end_time else None
    return ParsedGame(
        chesscom_uuid=game.uuid,
        url=game.url or None,
        pgn=game.pgn,
        time_control=game.time_control or None,
        time_class=game.time_class or None,
        rated=game.rated,
        rules=game.rules,
        end_time=end_time,
        user_color=user_color,
        white_username=white_name,
        black_username=black_name,
        white_rating=game.white.rating,
        black_rating=game.black.rating,
        result_white=result_white,
        result_black=result_black,
        user_result=user_result,
        termination=_termination(result_white, result_black),
        eco=_eco_code(game.eco or headers.get("ECO")) or _eco_code(headers.get("ECOUrl")),
        opening_name=game.opening or _opening_from_header(headers.get("ECOUrl")),
        moves=moves,
    )


def _parse_clock(comment: str | None) -> int | None:
    if not comment:
        return None
    match = CLK_RE.search(comment)
    if not match:
        return None
    hours, minutes, seconds = match.groups()
    return round((int(hours) * 3600 + int(minutes) * 60 + float(seconds)) * 1000)


def _time_control_ms(time_control: str) -> tuple[int | None, int | None]:
    """Return (base_ms, increment_ms); daily controls return (None, None)."""

    if not time_control or "/" in time_control:
        return None, None
    match = TIME_CONTROL_RE.match(time_control.strip())
    if not match:
        return None, None
    base_s = int(match.group(1))
    inc_s = int(match.group(2) or 0)
    return base_s * 1000, inc_s * 1000


def base_time_ms(time_control: str | None) -> int | None:
    base, _ = _time_control_ms(time_control or "")
    return base


def increment_ms(time_control: str | None) -> int | None:
    _, inc = _time_control_ms(time_control or "")
    return inc


def _user_result(result: str | None) -> str:
    value = (result or "").lower()
    if value in WIN_RESULTS:
        return "win"
    if value in LOSS_RESULTS:
        return "loss"
    return "draw"


def _termination(result_white: str | None, result_black: str | None) -> str | None:
    values = {(result_white or "").lower(), (result_black or "").lower()}
    mapping = {
        "checkmated": "checkmate",
        "resigned": "resignation",
        "timeout": "timeout",
        "abandoned": "abandoned",
        "agreed": "agreement",
        "repetition": "repetition",
        "stalemate": "stalemate",
        "insufficient": "insufficient_material",
        "50move": "fifty_move_rule",
        "timevsinsufficient": "timeout_vs_insufficient",
    }
    for key, value in mapping.items():
        if key in values:
            return value
    return None


def _opening_from_header(eco_url: str | None) -> str | None:
    if not eco_url:
        return None
    # ECOUrl looks like https://www.chess.com/openings/Italian-Game-Giuoco-Piano
    tail = eco_url.rstrip("/").rsplit("/", 1)[-1]
    return tail.replace("-", " ") or None


def _eco_code(value: str | None) -> str | None:
    """Chess.com sometimes puts an ECOUrl in the ECO header; keep only A00–E99."""

    if not value:
        return None
    match = re.search(r"\b([A-E]\d{2})\b", value)
    return match.group(1) if match else None
