"""Seed a realistic demo user.

Idempotent: removes and recreates the `demo` user. Uses synthetic evaluations so
frontend development and demos do not require network access. When Stockfish is
available it is used to pick the demo drill solutions and best-move hints;
otherwise a deterministic legal alternative is used as a fallback.

Usage: `python -m scripts.seed_demo`
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta
from typing import Any

import chess
from app.analysis.engine_pool import EnginePool
from app.core.config import settings
from app.core.types import ScenarioGoal, ScenarioType
from app.core.winprob import move_accuracy, win_pct
from app.db.models import (
    Game,
    GameStats,
    Move,
    MoveTag,
    Scenario,
    SkillScore,
    User,
    WeaknessProfile,
)
from app.db.session import session_scope
from app.scenarios.validator import MOTIF_HINTS
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

DEMO_USERNAME = "demo"
BASE_TIME = datetime(2026, 11, 20, 18, 0, tzinfo=UTC)

# (opening, ECO, user color, result, SAN line)
GAMES: list[tuple[str, str, str, str, list[str]]] = [
    (
        "Italian Game",
        "C50",
        "white",
        "win",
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
        "Sicilian Defense",
        "B20",
        "black",
        "loss",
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
        "Queen's Gambit Declined",
        "D30",
        "white",
        "draw",
        ["d4", "d5", "c4", "e6", "Nc3", "Nf6", "Bg5", "Be7", "e3", "O-O", "Nf3", "h6", "Bh4", "b6"],
    ),
    (
        "London System",
        "D02",
        "black",
        "win",
        ["d4", "Nf6", "Nf3", "g6", "Bf4", "Bg7", "e3", "d6", "h3", "O-O", "Be2", "Nbd7"],
    ),
    (
        "Caro-Kann Defense",
        "B12",
        "white",
        "loss",
        ["e4", "c6", "d4", "d5", "e5", "Bf5", "Nf3", "e6", "Be2", "c5", "O-O", "Nc6"],
    ),
    (
        "French Defense",
        "C00",
        "black",
        "win",
        ["e4", "e6", "d4", "d5", "Nc3", "Nf6", "e5", "Nfd7", "f4", "c5", "Nf3", "Nc6"],
    ),
    (
        "King's Indian Defense",
        "E60",
        "white",
        "win",
        ["d4", "Nf6", "c4", "g6", "Nc3", "Bg7", "e4", "d6", "Nf3", "O-O", "Be2", "e5"],
    ),
    (
        "Ruy Lopez",
        "C65",
        "black",
        "draw",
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
        "Scandinavian Defense",
        "B01",
        "white",
        "loss",
        ["e4", "d5", "exd5", "Qxd5", "Nc3", "Qa5", "d4", "Nf6", "Nf3", "c6", "Bc4", "Bf5"],
    ),
    (
        "Pirc Defense",
        "B07",
        "black",
        "win",
        ["e4", "d6", "d4", "Nf6", "Nc3", "g6", "Nf3", "Bg7", "Be2", "O-O", "O-O", "c6"],
    ),
]

BLUNDER_AT = {0: 9, 1: 8, 4: 7, 8: 6}  # game index -> ply of user blunder
MISSED_AT = {2: 7, 3: 6, 5: 8}

WEAKNESS_ITEMS = [
    {
        "key": "tag:allowed_fork",
        "category": "tactic",
        "label": "Allows knight forks (22 per 100 moves)",
        "occurrences": 4,
        "sample_size": 148,
        "rate": 0.027,
        "avg_win_loss": 24.1,
        "severity": 0.65,
        "example_move_ids": [],
    },
    {
        "key": "tag:hung_piece",
        "category": "tactic",
        "label": "Leaves pieces hanging (18 per 100 moves)",
        "occurrences": 3,
        "sample_size": 148,
        "rate": 0.020,
        "avg_win_loss": 31.5,
        "severity": 0.63,
        "example_move_ids": [],
    },
    {
        "key": "opening:B20:black",
        "category": "opening",
        "label": "Sicilian Defense: early deviations",
        "occurrences": 3,
        "sample_size": 4,
        "rate": 0.75,
        "avg_win_loss": 8.2,
        "severity": 0.42,
        "example_move_ids": [],
    },
    {
        "key": "time:trouble",
        "category": "time",
        "label": "Blunder rate doubles under 30s",
        "occurrences": 2,
        "sample_size": 10,
        "rate": 0.20,
        "avg_win_loss": 19.0,
        "severity": 0.38,
        "example_move_ids": [],
    },
    {
        "key": "conversion:lost_won",
        "category": "conversion",
        "label": "Lost won endgames (rook endings)",
        "occurrences": 2,
        "sample_size": 5,
        "rate": 0.40,
        "avg_win_loss": 35.0,
        "severity": 0.34,
        "example_move_ids": [],
    },
]


def _legal_san(board: chess.Board, san: str) -> chess.Move:
    return board.parse_san(san)


def _build_moves(board: chess.Board, line: list[str], user_color: str, game_idx: int) -> list[Move]:
    moves: list[Move] = []
    white_eval = 20
    for ply, san in enumerate(line, start=1):
        move = _legal_san(board, san)
        before = board.fen()
        uci = move.uci()
        # Best-move alternatives belong to the position before the user's move.
        # Collecting them after pushing picks the opponent's legal moves instead.
        legal_alternatives = [m.uci() for m in board.legal_moves if m.uci() != uci]
        board.push(move)
        color = "white" if ply % 2 == 1 else "black"
        is_user = color == user_color
        mover = chess.WHITE if color == "white" else chess.BLACK

        mover_eval = white_eval if mover == chess.WHITE else -white_eval
        # Soft deterministic drift, plus scripted blunders for the user.
        drift = int(12 * math.sin(ply / 4 + game_idx))
        if is_user and BLUNDER_AT.get(game_idx) == ply:
            drift -= 320 if mover == chess.WHITE else -320
        after_white = white_eval + (drift if mover == chess.WHITE else -drift)
        after_mover = after_white if mover == chess.WHITE else -after_white

        win_before = win_pct(max(-800, min(800, mover_eval)) // 2)
        win_after = win_pct(max(-800, min(800, after_mover)) // 2)
        win_loss = max(0.0, win_before - win_after)
        best_uci = uci
        classification = "best" if is_user and win_loss < 2 else "good"
        if is_user and BLUNDER_AT.get(game_idx) == ply:
            classification = "blunder"
            best_uci = legal_alternatives[0] if legal_alternatives else uci
            win_loss = max(win_loss, 28.0)
            win_after = win_before - win_loss
        elif is_user and MISSED_AT.get(game_idx) == ply:
            classification = "mistake"
            best_uci = legal_alternatives[0] if legal_alternatives else uci
            win_loss = max(win_loss, 16.0)

        moves.append(
            Move(
                ply=ply,
                color=color,
                san=san,
                uci=uci,
                fen_before=before,
                fen_after=board.fen(),
                clock_ms_after=max(5_000, 180_000 - ply * 3_500),
                time_spent_ms=2_500 + (ply % 5) * 400,
                eval_before_cp=mover_eval,
                eval_before_mate=None,
                eval_after_cp=after_mover,
                eval_after_mate=None,
                best_uci=best_uci,
                best_pv_uci=[best_uci],
                second_best_cp=after_mover - 30,
                win_before=win_before,
                win_after=win_after,
                win_loss=win_loss,
                accuracy=move_accuracy(win_before, win_after),
                classification=classification,
                phase="opening" if ply <= 20 else "middlegame",
                is_user_move=is_user,
            )
        )
        white_eval = after_white
    return moves


def _replay_pv(fen: str, pv: list[str]) -> list[str]:
    board = chess.Board(fen)
    out: list[str] = []
    for uci in pv[: settings.analysis.scenario_solution_max_plies]:
        try:
            move = chess.Move.from_uci(uci)
        except ValueError:
            break
        if move not in board.legal_moves:
            break
        out.append(uci)
        board.push(move)
    return out


def _engine_pv(
    engine: Any | None,
    fen: str,
    *,
    cache: dict[str, list[str] | None],
) -> list[str] | None:
    if engine is None:
        return None
    if fen in cache:
        return cache[fen]
    depth = settings.analysis.depth + settings.analysis.scenario_validation_extra_depth
    try:
        lines = engine.analyse(fen, depth, 3)
    except Exception:
        cache[fen] = None
        return None
    pv = _replay_pv(fen, lines[0].pv_uci) if lines and lines[0].pv_uci else []
    cache[fen] = pv or None
    return cache[fen]


def _scenario(
    user_id: int,
    game: Game,
    move: Move,
    scenario_type: ScenarioType,
    goal: ScenarioGoal,
    idx: int,
    *,
    engine: Any | None = None,
    pv_cache: dict[str, list[str] | None] | None = None,
) -> Scenario:
    board = chess.Board(move.fen_before)
    best = move.best_uci or move.uci
    pv = [best]
    b = board.copy()
    if chess.Move.from_uci(best) in b.legal_moves:
        b.push_uci(best)
        if b.legal_moves:
            pv.append(next(iter(b.legal_moves)).uci())

    engine_pv = _engine_pv(engine, move.fen_before, cache=pv_cache if pv_cache is not None else {})
    if engine_pv:
        best = engine_pv[0]
        pv = engine_pv
    # Keep the source move's stored best line in step with the drill.
    move.best_uci = best
    move.best_pv_uci = pv[: settings.analysis.scenario_solution_max_plies]

    motif = "fork" if scenario_type == "missed_tactic" else "hanging_piece"
    best_move = chess.Move.from_uci(best)
    piece = board.piece_at(best_move.from_square)
    piece_name = chess.piece_name(piece.piece_type) if piece is not None else "piece"
    return Scenario(
        user_id=user_id,
        fen=move.fen_before,
        fen_key=" ".join(move.fen_before.split()[:4]),
        side_to_move="white" if board.turn == chess.WHITE else "black",
        scenario_type=scenario_type,
        goal=goal.value,
        accepted_moves=[best],
        solution_pv_uci=pv,
        theme_tags=[motif],
        difficulty=2 + idx % 3,
        source_game_id=game.id,
        source_ply=move.ply,
        hint={
            "level1": MOTIF_HINTS[motif],
            "level2": f"Move the {piece_name} from {chess.square_name(best_move.from_square)}.",
        },
    )


def seed(
    session: Session,
    username: str = DEMO_USERNAME,
    *,
    engine: Any | None = None,
    use_engine: bool = True,
) -> User:
    existing = session.scalar(select(User).where(User.chesscom_username == username))
    if existing is not None:
        session.execute(delete(User).where(User.id == existing.id))
        session.flush()

    user = User(chesscom_username=username, last_synced_at=datetime.now(UTC))
    session.add(user)
    session.flush()

    games: list[Game] = []
    blunder_moves: list[tuple[Game, Move]] = []
    missed_moves: list[tuple[Game, Move]] = []
    for idx, (opening, eco, user_color, result, line) in enumerate(GAMES):
        board = chess.Board()
        move_rows = _build_moves(board, line, user_color, idx)
        opponent = ["magnus_demo", "tactics_pete", "endgame_anna", "blitz_bob"][idx % 4]
        game = Game(
            user_id=user.id,
            chesscom_uuid=f"demo-{idx:02d}",
            url=f"https://www.chess.com/game/demo/{idx}",
            pgn=f'[ECO "{eco}"]\n[Opening "{opening}"]\n\n' + " ".join(line),
            time_control="180+2" if idx % 2 == 0 else "600",
            time_class="blitz" if idx % 3 else "rapid",
            rated=True,
            rules="chess",
            end_time=BASE_TIME - timedelta(days=idx),
            user_color=user_color,
            white_username=username if user_color == "white" else opponent,
            black_username=opponent if user_color == "white" else username,
            white_rating=1350 if user_color == "white" else 1380 + idx * 4,
            black_rating=1380 + idx * 4 if user_color == "white" else 1350,
            result_white="win" if (result == "win") != (user_color == "black") else "resigned",
            result_black="resigned" if (result == "win") != (user_color == "black") else "win",
            user_result=result,
            termination="normal",
            eco=eco,
            opening_name=opening,
            ingest_status="tagged",
            analysis_depth=16,
        )
        session.add(game)
        session.flush()
        for row in move_rows:
            row.game_id = game.id
            session.add(row)
        session.flush()
        move_rows = list(game.moves)
        session.flush()
        user_moves = [m for m in move_rows if m.is_user_move]
        session.add(
            GameStats(
                game_id=game.id,
                acpl_white=28.4 if user_color == "white" else 41.2,
                acpl_black=41.2 if user_color == "white" else 28.4,
                accuracy_white=82.3 if user_color == "white" else 71.4,
                accuracy_black=71.4 if user_color == "white" else 82.3,
                blunders_user=1 if idx in BLUNDER_AT else 0,
                mistakes_user=1 if idx in MISSED_AT else 0,
                inaccuracies_user=2,
                opening_eval_ply20_user_pov=15 - idx * 4,
                time_trouble_entered_ply=32 if idx in {0, 4, 8} else None,
                final_phase="middlegame",
                endgame_type="rook" if idx % 3 == 0 else None,
            )
        )
        if idx in BLUNDER_AT:
            target = next((m for m in user_moves if m.classification == "blunder"), user_moves[-1])
            session.add(
                MoveTag(
                    move_id=target.id,
                    tag="hung_piece",
                    role="mistake_cause",
                    details={"motif": "hanging_piece", "squares": ["d5"], "pieces": ["queen"]},
                )
            )
            session.add(
                MoveTag(
                    move_id=target.id,
                    tag="allowed_tactic",
                    role="mistake_cause",
                    details={"motif": "fork", "squares": ["e5", "c6"], "pieces": ["knight"]},
                )
            )
            blunder_moves.append((game, target))
        if idx in MISSED_AT:
            target = next((m for m in user_moves if m.classification == "mistake"), user_moves[-1])
            session.add(
                MoveTag(
                    move_id=target.id,
                    tag="missed_tactic",
                    role="missed_opportunity",
                    details={"motif": "fork", "squares": ["e5"], "pieces": ["knight"]},
                )
            )
            missed_moves.append((game, target))
        games.append(game)

    session.flush()

    own_engine = False
    if engine is None and use_engine:
        try:
            candidate = EnginePool()
            _ = candidate.version  # raise early when Stockfish is not installed
            engine = candidate
            own_engine = True
        except Exception:
            engine = None
    pv_cache: dict[str, list[str] | None] = {}
    try:
        scenario_sources: list[tuple[Game, Move, ScenarioType, ScenarioGoal]] = []
        for g, m in blunder_moves[:3]:
            scenario_sources.append((g, m, "blunder_fix", ScenarioGoal.FIND_BEST_MOVE))
        for g, m in missed_moves[:3]:
            scenario_sources.append((g, m, "missed_tactic", ScenarioGoal.WIN_MATERIAL))
        for g, m in blunder_moves[:2]:
            scenario_sources.append((g, m, "recurring_motif", ScenarioGoal.FIND_BEST_MOVE))
        for idx, (g, m, st, goal) in enumerate(scenario_sources[:8]):
            session.add(_scenario(user.id, g, m, st, goal, idx, engine=engine, pv_cache=pv_cache))
    finally:
        if own_engine and engine is not None:
            engine.close()

    # Weakness examples point at real move ids.
    examples = [m.id for _, m in (blunder_moves + missed_moves)][:10]
    for pos, item in enumerate(WEAKNESS_ITEMS):
        item = dict(item)
        item["example_move_ids"] = examples[pos : pos + 3] or examples[:2]
        if pos == 0:
            item["example_move_ids"] = examples[:3]

    session.add(
        WeaknessProfile(
            user_id=user.id,
            scope_key="all",
            computed_at=datetime.now(UTC),
            window_games=10,
            items=WEAKNESS_ITEMS,
        )
    )
    session.add(
        SkillScore(
            user_id=user.id,
            scope_key="all",
            computed_at=datetime.now(UTC),
            window_games=10,
            dimensions=[
                {
                    "key": "tactics",
                    "score": 54.0,
                    "baseline_score": 62.0,
                    "delta_vs_baseline": -8.0,
                    "trend": 3.2,
                    "sample_size": 148,
                    "confidence": "medium",
                    "components": {"blunders_per_100": 2.0, "missed_tactic_rate": 0.31},
                    "baseline_source": "opponent_relative",
                    "baseline_estimated": False,
                },
                {
                    "key": "opening",
                    "score": 71.0,
                    "baseline_score": 68.0,
                    "delta_vs_baseline": 3.0,
                    "trend": -1.4,
                    "sample_size": 10,
                    "confidence": "medium",
                    "components": {"mean_eval_ply20": 12.0, "deviation_rate": 0.3},
                    "baseline_source": "static_estimate",
                    "baseline_estimated": True,
                },
                {
                    "key": "endgame",
                    "score": 48.0,
                    "baseline_score": 60.0,
                    "delta_vs_baseline": -12.0,
                    "trend": None,
                    "sample_size": 5,
                    "confidence": "low",
                    "components": {"conversion_rate": 0.4, "hold_rate": 0.5},
                    "baseline_source": "static_estimate",
                    "baseline_estimated": True,
                },
                {
                    "key": "time_management",
                    "score": 44.0,
                    "baseline_score": 57.0,
                    "delta_vs_baseline": -13.0,
                    "trend": 2.0,
                    "sample_size": 10,
                    "confidence": "low",
                    "components": {"time_trouble_rate": 0.3, "blunder_delta": 18.0},
                    "baseline_source": "static_estimate",
                    "baseline_estimated": True,
                },
                {
                    "key": "overall_accuracy",
                    "score": 77.0,
                    "baseline_score": 74.0,
                    "delta_vs_baseline": 3.0,
                    "trend": 1.5,
                    "sample_size": 10,
                    "confidence": "low",
                    "components": {"mean_accuracy": 77.0},
                    "baseline_source": "static_estimate",
                    "baseline_estimated": True,
                },
            ],
        )
    )
    session.flush()
    return user


def main() -> None:
    with session_scope() as session:
        user = seed(session)
        print(f"Seeded demo user {user.chesscom_username!r} (id={user.id})")
        print(f"Database: {settings.database_url}")


if __name__ == "__main__":
    main()
