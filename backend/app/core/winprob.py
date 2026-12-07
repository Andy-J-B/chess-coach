"""Win probability, accuracy and evaluation conversions (docs/00 §4).

Stored evaluations are always White POV. All win% values are mover POV.
"""

from __future__ import annotations

import math

import chess

from app.core.types import EvalScore

MATE_CP_BASE = 10000
CP_CLAMP = 1000


def mate_to_cp(mate: int | None) -> int:
    """Convert signed plies-to-mate (White POV) into ordering centipawns."""

    if mate is None:
        return 0
    sign = 1 if mate >= 0 else -1
    return sign * (MATE_CP_BASE - abs(mate))


def score_to_cp(score: EvalScore) -> int:
    return mate_to_cp(score.mate) if score.mate is not None else score.cp


def win_pct(cp: int) -> float:
    """Lichess win probability formula for a centipawn score (mover POV)."""

    cp = max(-CP_CLAMP, min(CP_CLAMP, cp))
    return 50.0 + 50.0 * (2.0 / (1.0 + math.exp(-0.00368208 * cp)) - 1.0)


def win_pct_from_cp(cp: int) -> float:
    return win_pct(cp)


def to_mover_pov(score: EvalScore, color: chess.Color) -> EvalScore:
    return score if color == chess.WHITE else EvalScore(cp=-score.cp, mate=_neg(score.mate))


def win_pct_from_score(score: EvalScore, pov: chess.Color) -> float:
    return win_pct(score_to_cp(to_mover_pov(score, pov)))


def _neg(value: int | None) -> int | None:
    return None if value is None else -value


def move_accuracy(win_before: float, win_after: float) -> float:
    """Lichess accuracy curve; 100 when the move did not lose win%."""

    if win_after >= win_before:
        return 100.0
    acc = 103.1668 * math.exp(-0.04354 * (win_before - win_after)) - 3.1669
    return max(0.0, min(100.0, acc))


def cp_loss(
    eval_before: EvalScore, eval_after: EvalScore, color: chess.Color, cap: int = 1000
) -> int:
    """Centipawn loss for the mover, capped (mate values flatten to the cap)."""

    before = score_to_cp(to_mover_pov(eval_before, color))
    after = score_to_cp(to_mover_pov(eval_after, color))
    loss = before - after
    if loss < 0:
        return 0
    return min(cap, loss)


def classify(
    win_loss: float,
    played_best: bool,
    *,
    excellent_max: float = 2.0,
    good_max: float = 5.0,
    inaccuracy_max: float = 10.0,
    mistake_max: float = 20.0,
) -> str:
    if played_best:
        return "best"
    if win_loss < excellent_max:
        return "excellent"
    if win_loss < good_max:
        return "good"
    if win_loss < inaccuracy_max:
        return "inaccuracy"
    if win_loss < mistake_max:
        return "mistake"
    return "blunder"
