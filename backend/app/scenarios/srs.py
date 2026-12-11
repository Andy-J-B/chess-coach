"""Leitner spaced repetition for scenarios (docs/05 §srs)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.types import WeaknessItem
from app.db.models import Scenario, ScenarioAttempt
from app.scenarios.focus import focus_for_item, matches_scenario
from app.tagging.weakness import compute_profile, load_profile

INTERVALS_DAYS = [0, 1, 3, 7, 21]
MAX_BOX = 5


def next_box(box: int, correct: bool) -> int:
    """Correct promotes one box (max 5); incorrect resets to box 1."""

    return min(MAX_BOX, box + 1) if correct else 1


def interval_days(box: int) -> int:
    return INTERVALS_DAYS[max(1, min(MAX_BOX, box)) - 1]


def due_at(box: int, now: datetime | None = None) -> datetime:
    return (now or datetime.now(UTC)) + timedelta(days=interval_days(box))


def previous_box(session: Session, scenario: Scenario) -> int:
    previous = session.scalar(
        select(ScenarioAttempt)
        .where(
            ScenarioAttempt.scenario_id == scenario.id,
            ScenarioAttempt.user_id == scenario.user_id,
        )
        .order_by(ScenarioAttempt.attempted_at.desc(), ScenarioAttempt.id.desc())
        .limit(1)
    )
    return previous.box if previous else 1


def queue(session: Session, user_id: int, limit: int = 10) -> list[Scenario]:
    """Never-attempted scenarios (weakness severity first) then due ones."""

    rows = list(session.scalars(select(Scenario).where(Scenario.user_id == user_id)))
    if not rows:
        return []
    attempts = session.scalars(
        select(ScenarioAttempt)
        .where(ScenarioAttempt.user_id == user_id)
        .order_by(ScenarioAttempt.attempted_at.desc(), ScenarioAttempt.id.desc())
    )
    latest: dict[int, ScenarioAttempt] = {}
    for attempt_row in attempts:
        latest.setdefault(attempt_row.scenario_id, attempt_row)

    items = load_profile(session, user_id, "all") or compute_profile(session, user_id)
    now = datetime.now(UTC)
    never: list[tuple[float, int, Scenario]] = []
    due: list[tuple[datetime, int, Scenario]] = []
    for row in rows:
        attempt = latest.get(row.id)
        if attempt is None:
            never.append((-_severity(row, items), row.id, row))
        elif attempt.due_at is not None and attempt.due_at <= now:
            due.append((attempt.due_at, row.id, row))
    never.sort(key=lambda item: (item[0], item[1]))
    due.sort(key=lambda item: (item[0], item[1]))
    ordered = [row for _, _, row in never] + [row for _, _, row in due]
    return ordered[:limit]


def _severity(scenario: Scenario, items: list[WeaknessItem]) -> float:
    tags = list(scenario.theme_tags or [])
    best = 0.0
    for item in items:
        if matches_scenario(scenario.scenario_type, tags, focus_for_item(item)):
            best = max(best, item.severity)
    return best
