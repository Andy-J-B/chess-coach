"""Skill scoring service: compute, baseline, trend, confidence, persist (docs/04)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from statistics import fmean
from typing import Literal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.timing import incr, timed
from app.core.types import SkillDimensionScore
from app.db.models import Game, SkillScore
from app.scoring.baselines import Baseline, get_baseline
from app.scoring.dimensions import DIMENSIONS, metrics_for
from app.scoring.mapping import score_dimension
from app.scoring.rows import Window, flip_window, load_window

logger = logging.getLogger(__name__)

EMPIRICAL_MIN_MOVES = 100
EMPIRICAL_MIN_GAMES = 10
RATING_TOLERANCE = 100


def compute_skills(
    session: Session,
    user_id: int,
    scope: str = "all",
    window: int | None = None,
) -> list[SkillDimensionScore]:
    """Compute one window of dimension scores (no persistence)."""

    cfg = settings.analysis
    size = window or cfg.scoring_window_games
    current = load_window(session, user_id, scope, size)
    if not current.games:
        return []
    previous = load_window(session, user_id, scope, size, offset=size)

    rating = _mean_rating(current)
    opponent = _opponent_window(current, rating)

    scores: list[SkillDimensionScore] = []
    for key in DIMENSIONS:
        if scope == "daily" and key == "time_management":
            continue
        metrics = metrics_for(key, current)
        sample_size, confidence = _confidence(key, current, metrics)
        if sample_size <= 0:
            continue

        score = score_dimension(key, metrics)
        baseline = _baseline(key, rating, scope, opponent)
        previous_score = _previous_score(key, previous)
        trend = None if previous_score is None else round(score - previous_score, 2)

        scores.append(
            SkillDimensionScore(
                key=key,  # type: ignore[arg-type]
                score=round(score, 2),
                baseline_score=None if baseline is None else round(baseline.score, 2),
                delta_vs_baseline=(None if baseline is None else round(score - baseline.score, 2)),
                trend=trend,
                sample_size=sample_size,
                confidence=confidence,
                components={name: round(value, 3) for name, value in metrics.items()},
                baseline_source=None if baseline is None else baseline.source,
                baseline_estimated=False if baseline is None else baseline.estimated,
            )
        )
    return scores


def persist_scores(
    session: Session,
    user_id: int,
    scope: str,
    scores: list[SkillDimensionScore],
    window_games: int,
) -> None:
    session.execute(
        delete(SkillScore).where(SkillScore.user_id == user_id, SkillScore.scope_key == scope)
    )
    session.add(
        SkillScore(
            user_id=user_id,
            scope_key=scope,
            computed_at=datetime.now(UTC),
            window_games=window_games,
            dimensions=[score.model_dump() for score in scores],
        )
    )
    session.flush()


def run(session: Session, user_id: int, game_ids: list[int]) -> None:
    """Recompute and persist every scope that has analysed games."""

    scopes = ["all"]
    if game_ids:
        classes = set(
            session.scalars(
                select(Game.time_class).where(Game.id.in_(game_ids), Game.time_class.is_not(None))
            )
        )
        scopes.extend(sorted(c for c in classes if c in {"bullet", "blitz", "rapid", "daily"}))
    size = settings.analysis.scoring_window_games
    for scope in dict.fromkeys(scopes):
        with timed("scoring.compute"):
            scores = compute_skills(session, user_id, scope=scope, window=size)
        if not scores:
            continue
        with timed("scoring.persist"):
            persist_scores(session, user_id, scope, scores, size)
        incr("scoring.scopes")


def load_scores(session: Session, user_id: int, scope: str = "all") -> list[SkillDimensionScore]:
    row = session.scalar(
        select(SkillScore)
        .where(SkillScore.user_id == user_id, SkillScore.scope_key == scope)
        .order_by(SkillScore.computed_at.desc())
        .limit(1)
    )
    if row is None:
        return []
    return [SkillDimensionScore.model_validate(item) for item in row.dimensions]


def _confidence(
    key: str, window: Window, metrics: dict[str, float]
) -> tuple[int, Literal["low", "medium", "high"]]:
    cfg = settings.analysis
    games = len(window.games)
    moves = len(window.user_moves())
    if key == "tactics":
        sample = moves
    elif key == "endgame":
        sample = int(metrics.get("endgame_games", 0))
    elif key == "opening":
        sample = games if metrics.get("opening_moves", 0) > 0 else 0
    elif key == "time_management":
        sample = games if metrics.get("outside_moves", 0) > 0 else 0
    else:
        sample = int(metrics.get("accuracy_games", 0))

    low = games < cfg.scoring_low_games or moves < 300 or (key == "endgame" and sample < 5)
    if low:
        return sample, "low"
    if games < cfg.scoring_medium_games:
        return sample, "medium"
    return sample, "high"


def _previous_score(key: str, previous: Window) -> float | None:
    if not previous.games:
        return None
    metrics = metrics_for(key, previous)
    sample, _ = _confidence(key, previous, metrics)
    if sample <= 0:
        return None
    return score_dimension(key, metrics)


def _baseline(
    key: str,
    rating: float | None,
    scope: str,
    opponent: Window | None,
) -> Baseline | None:
    empirical = _empirical_baseline(key, rating, opponent)
    if empirical is not None:
        return empirical
    return get_baseline(rating, scope, key)


def _empirical_baseline(key: str, rating: float | None, opponent: Window | None) -> Baseline | None:
    """Opponent-relative baseline once the matched sample is large enough."""

    if opponent is None or not opponent.games or key == "time_management":
        return None
    metrics = metrics_for(key, opponent)
    if key == "tactics":
        sufficient = metrics.get("user_moves", 0.0) >= EMPIRICAL_MIN_MOVES
    elif key == "overall_accuracy":
        sufficient = metrics.get("accuracy_games", 0.0) >= EMPIRICAL_MIN_GAMES
    else:
        sufficient = (
            len(opponent.games) >= EMPIRICAL_MIN_GAMES
            and metrics.get("opening_moves" if key == "opening" else "endgame_games", 0.0) > 0
        )
    if not sufficient:
        return None
    low = int((rating or 0) - RATING_TOLERANCE)
    high = int((rating or 0) + RATING_TOLERANCE)
    return Baseline(
        metrics=metrics,
        score=score_dimension(key, metrics),
        source=f"opponents rated {low}-{high}",
        estimated=False,
    )


def _opponent_window(window: Window, rating: float | None) -> Window | None:
    if rating is None:
        return None
    flipped = flip_window(window)
    matched = {
        game.id
        for game in flipped.games
        if game.user_rating is not None and abs(game.user_rating - rating) <= RATING_TOLERANCE
    }
    if not matched:
        return None
    return Window(
        games=tuple(game for game in flipped.games if game.id in matched),
        moves=tuple(move for move in flipped.moves if move.game_id in matched),
    )


def _mean_rating(window: Window) -> float | None:
    ratings = [game.user_rating for game in window.games if game.user_rating is not None]
    return fmean(ratings) if ratings else None
