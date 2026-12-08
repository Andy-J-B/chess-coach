"""Piecewise-linear raw-metric → 0–100 mappings (docs/04 §dimensions)."""

from __future__ import annotations

import itertools
from collections.abc import Iterable

Anchor = tuple[float, float]

# Anchors are (raw_value, score) pairs with strictly increasing raw values.
# For leak metrics the score decreases as the raw value grows.
ANCHORS: dict[str, list[Anchor]] = {
    "blunder_rate": [(0, 100), (2, 90), (5, 72), (10, 50), (16, 30), (25, 12), (40, 0)],
    "hung_piece_rate": [(0, 100), (1, 92), (3, 75), (6, 55), (10, 35), (18, 12), (30, 0)],
    "opportunity_conversion": [
        (0, 0),
        (0.2, 20),
        (0.4, 45),
        (0.55, 60),
        (0.7, 75),
        (0.85, 90),
        (1, 100),
    ],
    "accuracy": [
        (0, 0),
        (40, 15),
        (55, 30),
        (65, 42),
        (75, 55),
        (82, 70),
        (90, 84),
        (95, 93),
        (100, 100),
    ],
    "eval_ply20": [
        (-500, 0),
        (-300, 15),
        (-150, 35),
        (-50, 50),
        (0, 60),
        (50, 72),
        (150, 88),
        (300, 100),
    ],
    "deviation_rate": [(0, 100), (0.1, 90), (0.25, 70), (0.4, 50), (0.6, 25), (0.85, 5), (1, 0)],
    "conversion_rate": [
        (0, 0),
        (0.2, 20),
        (0.4, 45),
        (0.55, 62),
        (0.7, 78),
        (0.85, 92),
        (1, 100),
    ],
    "hold_rate": [(0, 0), (0.2, 20), (0.4, 45), (0.55, 62), (0.7, 78), (0.85, 92), (1, 100)],
    "trouble_fraction": [
        (0, 100),
        (0.1, 92),
        (0.25, 80),
        (0.4, 65),
        (0.55, 50),
        (0.75, 25),
        (1, 0),
    ],
    "trouble_blunder_rate": [
        (0, 100),
        (2, 90),
        (5, 72),
        (10, 50),
        (16, 30),
        (25, 12),
        (40, 0),
    ],
    "timeout_loss_rate": [
        (0, 100),
        (0.02, 92),
        (0.05, 80),
        (0.1, 60),
        (0.2, 30),
        (0.35, 0),
    ],
}


def _validate(anchors: Iterable[Anchor]) -> list[Anchor]:
    points = list(anchors)
    if len(points) < 2:
        raise ValueError("at least two anchors are required")
    for (raw_a, _), (raw_b, _) in itertools.pairwise(points):
        if raw_b <= raw_a:
            raise ValueError("anchor raw values must be strictly increasing")
    return points


def piecewise_linear(value: float, anchors: Iterable[Anchor]) -> float:
    """Clamp ``value`` to the anchor range and interpolate its score.

    The score may increase or decrease with the raw value; monotonicity is
    inherited from the anchor ordering.
    """

    points = _validate(anchors)
    if value != value:  # NaN
        return 0.0
    if value <= points[0][0]:
        return _clamp(points[0][1])
    if value >= points[-1][0]:
        return _clamp(points[-1][1])
    for (raw_a, score_a), (raw_b, score_b) in itertools.pairwise(points):
        if raw_a <= value <= raw_b:
            ratio = (value - raw_a) / (raw_b - raw_a)
            return _clamp(score_a + ratio * (score_b - score_a))
    return 0.0  # pragma: no cover - covered by the clamps above


def _clamp(score: float) -> float:
    if score != score:  # NaN
        return 0.0
    return max(0.0, min(100.0, score))


def _weighted(parts: list[tuple[float | None, float]]) -> float:
    available = [(score, weight) for score, weight in parts if score is not None]
    total_weight = sum(weight for _, weight in available)
    if total_weight <= 0:
        return 0.0
    return _clamp(sum(score * weight for score, weight in available) / total_weight)


def tactics_score(metrics: dict[str, float]) -> float:
    conversion = metrics.get("opportunity_conversion")
    conversion_part = (
        piecewise_linear(conversion, ANCHORS["opportunity_conversion"])
        if metrics.get("tactic_opportunities", 0) > 0 and conversion is not None
        else None
    )
    return _weighted(
        [
            (piecewise_linear(metrics.get("blunder_rate", 0.0), ANCHORS["blunder_rate"]), 0.45),
            (conversion_part, 0.35),
            (
                piecewise_linear(metrics.get("hung_piece_rate", 0.0), ANCHORS["hung_piece_rate"]),
                0.20,
            ),
        ]
    )


def opening_score(metrics: dict[str, float]) -> float:
    return _weighted(
        [
            (piecewise_linear(metrics.get("accuracy", 0.0), ANCHORS["accuracy"]), 0.50),
            (piecewise_linear(metrics.get("eval_ply20", 0.0), ANCHORS["eval_ply20"]), 0.30),
            (
                piecewise_linear(metrics.get("deviation_rate", 0.0), ANCHORS["deviation_rate"]),
                0.20,
            ),
        ]
    )


def endgame_score(metrics: dict[str, float]) -> float:
    conversion = (
        piecewise_linear(metrics["conversion_rate"], ANCHORS["conversion_rate"])
        if metrics.get("conversion_games", 0) > 0
        else None
    )
    hold = (
        piecewise_linear(metrics["hold_rate"], ANCHORS["hold_rate"])
        if metrics.get("hold_games", 0) > 0
        else None
    )
    return _weighted(
        [
            (piecewise_linear(metrics.get("accuracy", 0.0), ANCHORS["accuracy"]), 0.40),
            (conversion, 0.35),
            (hold, 0.25),
        ]
    )


def time_score(metrics: dict[str, float]) -> float:
    outside = metrics.get("outside_blunder_rate")
    trouble = metrics.get("trouble_blunder_rate")
    excess = None
    if outside is not None and trouble is not None:
        excess = max(0.0, trouble - outside)
    return _weighted(
        [
            (
                piecewise_linear(metrics.get("outside_blunder_rate", 0.0), ANCHORS["blunder_rate"]),
                0.40,
            ),
            (
                piecewise_linear(excess, ANCHORS["blunder_rate"]) if excess is not None else None,
                0.30,
            ),
            (
                piecewise_linear(metrics.get("trouble_fraction", 0.0), ANCHORS["trouble_fraction"]),
                0.15,
            ),
            (
                piecewise_linear(
                    metrics.get("timeout_loss_rate", 0.0), ANCHORS["timeout_loss_rate"]
                ),
                0.15,
            ),
        ]
    )


def overall_accuracy_score(metrics: dict[str, float]) -> float:
    return piecewise_linear(metrics.get("accuracy", 0.0), ANCHORS["accuracy"])


SCORERS = {
    "tactics": tactics_score,
    "opening": opening_score,
    "endgame": endgame_score,
    "time_management": time_score,
    "overall_accuracy": overall_accuracy_score,
}


def score_dimension(key: str, metrics: dict[str, float]) -> float:
    try:
        scorer = SCORERS[key]
    except KeyError as exc:  # pragma: no cover - programmer error
        raise ValueError(f"unknown dimension {key!r}") from exc
    return _clamp(scorer(metrics))
