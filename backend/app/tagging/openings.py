"""Minimal bundled opening book (SAN prefixes, longest-prefix match).

The full Lichess `chess-openings` TSV is CC0 and can replace this table later;
the MVP keeps a compact, auditable subset so theory departure is deterministic.
"""

from __future__ import annotations

import chess

# (ECO, name, SAN line)
OPENINGS: list[tuple[str, str, list[str]]] = [
    ("C50", "Italian Game", ["e4", "e5", "Nf3", "Nc6", "Bc4"]),
    (
        "C50",
        "Italian Game: Main Line",
        ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "c3", "Nf6", "d3", "d6"],
    ),
    ("C65", "Ruy Lopez", ["e4", "e5", "Nf3", "Nc6", "Bb5"]),
    (
        "C65",
        "Ruy Lopez: Morphy Defense",
        ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6", "Ba4", "Nf6", "O-O", "Be7"],
    ),
    ("B20", "Sicilian Defense", ["e4", "c5"]),
    (
        "B20",
        "Sicilian Defense: Open",
        ["e4", "c5", "Nf3", "d6", "d4", "cxd4", "Nxd4", "Nf6", "Nc3", "a6"],
    ),
    ("B12", "Caro-Kann Defense", ["e4", "c6", "d4", "d5"]),
    ("C00", "French Defense", ["e4", "e6", "d4", "d5"]),
    ("D02", "London System", ["d4", "Nf6", "Nf3", "g6", "Bf4"]),
    (
        "D30",
        "Queen's Gambit Declined",
        ["d4", "d5", "c4", "e6", "Nc3", "Nf6", "Bg5", "Be7"],
    ),
    ("D06", "Queen's Gambit", ["d4", "d5", "c4"]),
    ("E60", "King's Indian Defense", ["d4", "Nf6", "c4", "g6", "Nc3", "Bg7"]),
    ("B01", "Scandinavian Defense", ["e4", "d5"]),
    ("B07", "Pirc Defense", ["e4", "d6", "d4", "Nf6", "Nc3", "g6"]),
    ("B10", "Caro-Kann Defense: Advance", ["e4", "c6", "d4", "d5", "e5"]),
    ("B21", "Sicilian Defense: Smith-Morra", ["e4", "c5", "d4", "cxd4", "c3"]),
    ("D00", "Queen's Pawn Game", ["d4", "d5"]),
    ("A45", "Indian Game", ["d4", "Nf6"]),
    ("A00", "Van't Kruijs Opening", ["e3"]),
    ("B00", "King's Pawn Opening", ["e4"]),
]


def _san_line(moves_uci: list[str]) -> list[str]:
    board = chess.Board()
    out: list[str] = []
    for uci in moves_uci:
        try:
            move = chess.Move.from_uci(uci)
        except ValueError:
            break
        if move not in board.legal_moves:
            break
        out.append(board.san(move))
        board.push(move)
    return out


def opening_for(moves_uci: list[str]) -> tuple[str | None, str | None, int | None]:
    """Return (eco, name, ply_of_departure).

    `ply_of_departure` is the 1-based ply where the game first leaves the
    longest matching opening line, or None while still in book / at an unknown
    early position.
    """

    sand = _san_line(moves_uci)
    if not sand:
        return None, None, None

    best: tuple[str, str, int] | None = None
    for eco, name, line in OPENINGS:
        matched = 0
        for own, played in zip(line, sand, strict=False):
            if own != played:
                break
            matched += 1
        if best is None or matched > best[2]:
            best = (eco, name, matched)
    if best is None or best[2] == 0:
        return None, None, 1 if sand else None

    eco, name, matched = best
    if matched < len(sand):
        return eco, name, matched + 1
    return eco, name, None
