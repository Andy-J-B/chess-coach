"""Chess board helpers shared across modules (docs/02 §2.1)."""

from __future__ import annotations

import chess

PIECE_VALUES: dict[int, int] = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 0,
}


def fen_key(fen: str) -> str:
    """Return the first four FEN fields (drops move counters)."""

    fields = fen.strip().split()
    if len(fields) < 4:
        raise ValueError(f"Invalid FEN: {fen!r}")
    return " ".join(fields[:4])


def board_from_fen(fen: str) -> chess.Board:
    return chess.Board(fen)


def uci_to_san(fen: str, uci: str) -> str:
    """Convert a UCI move to SAN in the given position."""

    board = chess.Board(fen)
    move = chess.Move.from_uci(uci)
    if move not in board.legal_moves:
        raise ValueError(f"Illegal move {uci} in position {fen}")
    san = board.san(move)
    board.push(move)
    return san


def pv_to_san(fen: str, pv_uci: list[str]) -> list[str]:
    """Convert a principal variation to SAN, stopping at the first illegal move."""

    board = chess.Board(fen)
    out: list[str] = []
    for uci in pv_uci:
        try:
            move = chess.Move.from_uci(uci)
        except ValueError:
            break
        if move not in board.legal_moves:
            break
        out.append(board.san(move))
        board.push(move)
    return out


def piece_value(piece_type: int | None) -> int:
    if piece_type is None:
        return 0
    return PIECE_VALUES.get(piece_type, 0)


def material_count(board: chess.Board) -> int:
    """Material balance in pawn units from White's POV (positive = White ahead)."""

    white = sum(piece_value(pt) * len(board.pieces(pt, chess.WHITE)) for pt in PIECE_VALUES)
    black = sum(piece_value(pt) * len(board.pieces(pt, chess.BLACK)) for pt in PIECE_VALUES)
    return white - black


def material_by_color(board: chess.Board, color: chess.Color) -> int:
    sign = 1 if color == chess.WHITE else -1
    return sign * material_count(board)


def non_pawn_piece_count(board: chess.Board) -> int:
    return sum(
        len(board.pieces(pt, color))
        for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
        for color in (chess.WHITE, chess.BLACK)
    )


def color_name(color: chess.Color) -> str:
    return "white" if color == chess.WHITE else "black"


def color_from_name(name: str) -> chess.Color:
    return chess.WHITE if name.lower() == "white" else chess.BLACK


def move_number(fen: str, ply: int) -> int:
    """Full-move number for a 1-based ply."""

    return (ply + 1) // 2
