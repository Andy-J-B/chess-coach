"""Generate deterministic, realistic PubAPI JSON fixtures.

Run from backend/: `python tests/fixtures/chesscom/build.py`
The generated JSON is committed; CI never calls the live API.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import chess

HERE = Path(__file__).resolve().parent
USER = "fixture_user"

OPENINGS = [
    (
        "C50",
        "Italian Game",
        [
            "e4",
            "e5",
            "Nf3",
            "Nc6",
            "Bc4",
            "Bc5",
            "c3",
            "Nf6",
            "d3",
            "d6",
            "O-O",
            "O-O",
            "Re1",
            "a6",
            "Bb3",
            "Ba7",
        ],
    ),
    (
        "B20",
        "Sicilian Defense",
        [
            "e4",
            "c5",
            "Nf3",
            "d6",
            "d4",
            "cxd4",
            "Nxd4",
            "Nf6",
            "Nc3",
            "a6",
            "Be3",
            "e5",
            "Nb3",
            "Be7",
        ],
    ),
    (
        "D30",
        "Queen's Gambit Declined",
        ["d4", "d5", "c4", "e6", "Nc3", "Nf6", "Bg5", "Be7", "e3", "O-O", "Nf3", "h6", "Bh4", "b6"],
    ),
    (
        "D02",
        "London System",
        ["d4", "Nf6", "Nf3", "g6", "Bf4", "Bg7", "e3", "d6", "h3", "O-O", "Be2", "Nbd7"],
    ),
    (
        "B12",
        "Caro-Kann Defense",
        ["e4", "c6", "d4", "d5", "e5", "Bf5", "Nf3", "e6", "Be2", "c5", "O-O", "Nc6"],
    ),
    (
        "C00",
        "French Defense",
        ["e4", "e6", "d4", "d5", "Nc3", "Nf6", "e5", "Nfd7", "f4", "c5", "Nf3", "Nc6"],
    ),
    (
        "E60",
        "King's Indian Defense",
        ["d4", "Nf6", "c4", "g6", "Nc3", "Bg7", "e4", "d6", "Nf3", "O-O", "Be2", "e5"],
    ),
    (
        "C65",
        "Ruy Lopez",
        [
            "e4",
            "e5",
            "Nf3",
            "Nc6",
            "Bb5",
            "a6",
            "Ba4",
            "Nf6",
            "O-O",
            "Be7",
            "Re1",
            "b5",
            "Bb3",
            "d6",
        ],
    ),
    (
        "B01",
        "Scandinavian Defense",
        ["e4", "d5", "exd5", "Qxd5", "Nc3", "Qa5", "d4", "Nf6", "Nf3", "c6", "Bc4", "Bf5"],
    ),
    (
        "B07",
        "Pirc Defense",
        ["e4", "d6", "d4", "Nf6", "Nc3", "g6", "Nf3", "Bg7", "Be2", "O-O", "O-O", "c6"],
    ),
]

OUTCOMES = [
    ("win", "resigned"),
    ("checkmated", "win"),
    ("win", "timeout"),
    ("agreed", "agreed"),
    ("repetition", "repetition"),
    ("insufficient", "insufficient"),
    ("50move", "50move"),
    ("abandoned", "win"),
    ("stalemate", "stalemate"),
    ("win", "checkmated"),
    ("resigned", "win"),
    ("timevsinsufficient", "win"),
]

FORMATS = [
    ("blitz", "180+2"),
    ("blitz", "300+3"),
    ("rapid", "600"),
    ("rapid", "900+10"),
    ("bullet", "60"),
    ("daily", "1/86400"),
]


def clock(ms: int) -> str:
    total = max(0, ms)
    hours, rem = divmod(total, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    seconds = rem / 1000
    return f"{hours}:{minutes:02d}:{seconds:04.1f}"


def build_pgn(
    line: list[str],
    white: str,
    black: str,
    result: str,
    eco: str,
    opening: str,
    time_control: str,
    *,
    clocks: bool = True,
    start_fen: str | None = None,
) -> str:
    board = chess.Board(start_fen) if start_fen else chess.Board()
    base_s, _, inc_s = time_control.partition("+")
    base_ms = int(base_s) * 1000 if base_s.isdigit() else 180_000
    inc_ms = int(inc_s) * 1000 if inc_s.isdigit() else 0
    clock_ms = {"white": base_ms, "black": base_ms}
    tokens: list[str] = []
    for idx, san in enumerate(line, start=1):
        move = board.parse_san(san)
        color = "white" if board.turn == chess.WHITE else "black"
        board.push(move)
        if clocks:
            spent = 3_000 + (idx * 1_700) % 9_000
            clock_ms[color] = max(0, clock_ms[color] - spent + inc_ms)
            comment = f"{{[%clk {clock(clock_ms[color])}]}}"
        else:
            comment = ""
        if board.turn == chess.BLACK or idx == 1:
            move_no = (idx + 1) // 2
            if color == "white":
                tokens.append(f"{move_no}. {san} {comment}".strip())
            else:
                tokens.append(f"{move_no}... {san} {comment}".strip())
        else:
            tokens.append(f"{san} {comment}".strip())
    result_header = result
    headers = [
        f'[Event "Fixture {opening}"]',
        '[Site "https://www.chess.com/game/demo"]',
        f'[Date "2026.11.{10 + (len(line) % 18):02d}"]',
        f'[White "{white}"]',
        f'[Black "{black}"]',
        f'[Result "{result_header}"]',
        f'[ECO "{eco}"]',
        f'[ECOUrl "https://www.chess.com/openings/{opening.replace(" ", "-")}"]',
        f'[TimeControl "{time_control}"]',
        '[Termination "Normal"]',
        "",
    ]
    return "\n".join(headers) + " ".join(tokens) + f" {result_header}"


def main() -> None:
    months = [(2026, 11, 16), (2026, 10, 10), (2026, 9, 6)]
    archives: list[str] = []
    total = 0
    for year, month, count in months:
        games: list[dict[str, object]] = []
        for n in range(count):
            idx = total
            total += 1
            eco, opening, line = OPENINGS[idx % len(OPENINGS)]
            time_class, time_control = FORMATS[idx % len(FORMATS)]
            user_is_white = idx % 2 == 0
            white = USER if user_is_white else f"opponent_{idx:02d}"
            black = f"opponent_{idx:02d}" if user_is_white else USER
            white_result, black_result = OUTCOMES[idx % len(OUTCOMES)]
            result = (
                "1-0" if white_result == "win" else "0-1" if black_result == "win" else "1/2-1/2"
            )
            end_time = (
                int(datetime(year, month, 10 + (n % 18), 12, 0, tzinfo=UTC).timestamp()) - n * 3600
            )
            rules = "chess"
            initial_setup = None
            fen = None
            if idx in {4, 13}:
                initial_setup = "1"
                fen = "rkrbbnnq/pppppppp/8/8/8/8/PPPPPPPP/RKRBBNNQ w KQkq - 0 1"
                rules = "chess"
            if idx == 7:
                rules = "chess960"
            if initial_setup:
                line = []
            short = idx in {9, 21}
            if short:
                line = line[:3]
            game = {
                "url": f"https://www.chess.com/game/fixture-{idx}",
                "pgn": build_pgn(
                    line,
                    white,
                    black,
                    result,
                    eco,
                    opening,
                    time_control,
                    clocks=time_class != "daily",
                    start_fen=fen,
                ),
                "time_control": time_control,
                "time_class": time_class,
                "rated": idx % 3 != 0,
                "rules": rules,
                "end_time": end_time,
                "uuid": f"fixture-{idx:04d}",
                "white": {"username": white, "rating": 1200 + idx * 7, "result": white_result},
                "black": {"username": black, "rating": 1190 + idx * 9, "result": black_result},
                "accuracies": ({"white": 82.4, "black": 74.1} if idx % 4 == 0 else None),
            }
            if initial_setup:
                game["initial_setup"] = initial_setup
                game["fen"] = fen
            games.append(game)
        path = HERE / f"{year}_{month:02d}.json"
        path.write_text(json.dumps({"games": games}, indent=2) + "\n")
        archives.append(f"https://api.chess.com/pub/player/{USER}/games/{year}/{month:02d}")
    (HERE / "archives.json").write_text(json.dumps({"archives": archives}, indent=2) + "\n")
    print(f"wrote {total} games across {len(months)} months")


if __name__ == "__main__":
    main()
