"""Per-game aggregate stats (docs/02 §2.6).

MVP choice: accuracy uses the arithmetic mean of per-move Lichess accuracy
(volatility weighting is a future improvement). ACPL caps each move at 1000cp.
"""

from __future__ import annotations

import chess
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.chess_utils import board_from_fen
from app.core.config import settings
from app.core.types import EvalScore
from app.core.winprob import cp_loss
from app.db.models import Game, GameStats, Move


def compute_game_stats(session: Session, game: Game) -> GameStats:
    cfg = settings.analysis
    moves = list(session.scalars(select(Move).where(Move.game_id == game.id).order_by(Move.ply)))
    by_color: dict[str, list[Move]] = {"white": [], "black": []}
    for move in moves:
        by_color[move.color].append(move)

    acpl = {color: _acpl(rows, color, cfg.acpl_cap_cp) for color, rows in by_color.items()}
    accuracy = {color: _mean_accuracy(rows) for color, rows in by_color.items()}
    user_moves = by_color[game.user_color]
    counts = {
        "blunder": sum(1 for m in user_moves if m.classification == "blunder"),
        "mistake": sum(1 for m in user_moves if m.classification == "mistake"),
        "inaccuracy": sum(1 for m in user_moves if m.classification == "inaccuracy"),
    }

    opening_move = next((m for m in moves if m.ply >= 20), moves[-1] if moves else None)
    opening_eval = None
    if opening_move is not None and opening_move.eval_after_cp is not None:
        opening_eval = opening_move.eval_after_cp
        if game.user_color == "black":
            opening_eval = -opening_eval

    final_phase = moves[-1].phase if moves else None
    stats = session.get(GameStats, game.id)
    if stats is None:
        stats = GameStats(game_id=game.id)
        session.add(stats)
    stats.acpl_white = acpl["white"]
    stats.acpl_black = acpl["black"]
    stats.accuracy_white = accuracy["white"]
    stats.accuracy_black = accuracy["black"]
    stats.blunders_user = counts["blunder"]
    stats.mistakes_user = counts["mistake"]
    stats.inaccuracies_user = counts["inaccuracy"]
    stats.opening_eval_ply20_user_pov = opening_eval
    stats.final_phase = final_phase
    session.flush()
    return stats


def _acpl(rows: list[Move], color: str, cap: int) -> float | None:
    losses: list[int] = []
    for move in rows:
        if move.eval_before_cp is None or move.eval_after_cp is None:
            continue
        before = EvalScore(cp=move.eval_before_cp, mate=move.eval_before_mate)
        after = EvalScore(cp=move.eval_after_cp, mate=move.eval_after_mate)
        losses.append(cp_loss(before, after, chess.WHITE if color == "white" else chess.BLACK, cap))
    if not losses:
        return None
    return sum(losses) / len(losses)


def _mean_accuracy(rows: list[Move]) -> float | None:
    values = [move.accuracy for move in rows if move.accuracy is not None]
    if not values:
        return None
    return sum(values) / len(values)


def endgame_type_at_first_endgame(session: Session, game_id: int) -> str | None:
    """Plan 03 helper: material signature at the first endgame position."""

    from app.analysis.phases import endgame_type

    move = session.scalar(
        select(Move)
        .where(Move.game_id == game_id, Move.phase == "endgame")
        .order_by(Move.ply)
        .limit(1)
    )
    if move is None:
        return None
    return endgame_type(board_from_fen(move.fen_before))
