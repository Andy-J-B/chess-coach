"""Grounded coach service with caching and template fallback (docs/06 §6)."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections import deque
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.coach.client import LLMClient, default_client
from app.coach.facts import MoveFacts, ProfileFacts, build_move_facts, build_profile_facts
from app.coach.prompts import (
    PROMPT_VERSION,
    build_move_prompt,
    build_profile_prompt,
)
from app.coach.templates import move_template, profile_template
from app.coach.validator import (
    CoachText,
    ProfileText,
    validate_move_text,
    validate_profile_text,
)
from app.core.config import settings
from app.core.errors import NotFound, ValidationFailed
from app.core.types import CoachExplanation
from app.db.models import CoachExplanationRow, Game, Move, User

logger = logging.getLogger(__name__)

TEMPLATE_MODEL = "template"
TEMPLATE_PROVIDER = "template"
EXPLAINABLE = {"inaccuracy", "mistake", "blunder"}
MAX_LLM_ATTEMPTS = 2

_CALLS: dict[int, deque[float]] = {}


class RateLimiter:
    def __init__(self, limit: int) -> None:
        self.limit = limit

    def allow(self, user_id: int, now: float | None = None) -> bool:
        moment = now if now is not None else time.monotonic()
        events = _CALLS.setdefault(user_id, deque())
        cutoff = moment - 3600.0
        while events and events[0] < cutoff:
            events.popleft()
        if len(events) >= self.limit:
            return False
        events.append(moment)
        return True


def explain_move(
    session: Session,
    move: Move | int,
    *,
    client: LLMClient | None = None,
    use_cache: bool = True,
) -> CoachExplanation:
    row = session.get(Move, move) if isinstance(move, int) else move
    if row is None:
        raise NotFound(f"move {move} not found")
    if not row.is_user_move or (row.classification or "") not in EXPLAINABLE:
        raise ValidationFailed("only user inaccuracies, mistakes and blunders can be explained")

    facts = build_move_facts(session, row)
    llm = client if client is not None else default_client()
    provider, model = _identity(llm)
    key = cache_key(facts, provider, model)
    cached = _load_cached(session, key) if use_cache else None
    if cached is not None:
        cached_text = CoachText.model_validate(cached.text)
        return _move_explanation(
            cached_text,
            used_fallback=cached.used_fallback,
            validated=cached.validated,
            cached=True,
        )

    if llm is None:
        fallback = move_template(facts)
        _store(
            session,
            key=key,
            subject_type="move",
            subject_id=row.id,
            facts=facts.model_dump(mode="json"),
            provider=TEMPLATE_PROVIDER,
            model=TEMPLATE_MODEL,
            text=fallback.model_dump(mode="json"),
            validated=True,
            used_fallback=True,
        )
        return _move_explanation(fallback, used_fallback=True, validated=True, cached=False)

    limiter = RateLimiter(settings.coach_max_calls_per_hour)
    if not limiter.allow(_user_id(session, row)):
        logger.info("coach rate limit hit for user %s", _user_id(session, row))
        fallback = move_template(facts)
        fallback_key = cache_key(facts, TEMPLATE_PROVIDER, TEMPLATE_MODEL)
        _store(
            session,
            key=fallback_key,
            subject_type="move",
            subject_id=row.id,
            facts=facts.model_dump(mode="json"),
            provider=TEMPLATE_PROVIDER,
            model=TEMPLATE_MODEL,
            text=fallback.model_dump(mode="json"),
            validated=True,
            used_fallback=True,
        )
        return _move_explanation(fallback, used_fallback=True, validated=True, cached=False)

    system, user = build_move_prompt(facts)
    text, validated, error = _try_move_text(llm, system, user, facts)
    if text is None:
        logger.info("coach fallback for move %s: %s", row.id, error)
        fallback = move_template(facts)
        _store(
            session,
            key=key,
            subject_type="move",
            subject_id=row.id,
            facts=facts.model_dump(mode="json"),
            provider=provider,
            model=model,
            text=fallback.model_dump(mode="json"),
            validated=False,
            used_fallback=True,
        )
        return _move_explanation(fallback, used_fallback=True, validated=False, cached=False)

    _store(
        session,
        key=key,
        subject_type="move",
        subject_id=row.id,
        facts=facts.model_dump(mode="json"),
        provider=provider,
        model=model,
        text=text.model_dump(mode="json"),
        validated=validated,
        used_fallback=False,
    )
    return _move_explanation(text, used_fallback=False, validated=True, cached=False)


def explain_profile(
    session: Session,
    user: User | int,
    scope: str = "all",
    *,
    client: LLMClient | None = None,
    use_cache: bool = True,
) -> CoachExplanation:
    row = session.get(User, user) if isinstance(user, int) else user
    if row is None:
        raise NotFound(f"user {user} not found")

    facts = build_profile_facts(session, row.id, scope)
    llm = client if client is not None else default_client()
    provider, model = _identity(llm)
    key = cache_key(facts, provider, model)
    cached = _load_cached(session, key) if use_cache else None
    if cached is not None:
        cached_text = ProfileText.model_validate(cached.text)
        return _profile_explanation(
            cached_text,
            used_fallback=cached.used_fallback,
            validated=cached.validated,
            cached=True,
        )

    if llm is None:
        fallback = profile_template(facts)
        _store(
            session,
            key=key,
            subject_type="profile",
            subject_id=row.id,
            facts=facts.model_dump(mode="json"),
            provider=TEMPLATE_PROVIDER,
            model=TEMPLATE_MODEL,
            text=fallback.model_dump(mode="json"),
            validated=True,
            used_fallback=True,
        )
        return _profile_explanation(fallback, used_fallback=True, validated=True, cached=False)

    limiter = RateLimiter(settings.coach_max_calls_per_hour)
    if not limiter.allow(row.id):
        logger.info("coach rate limit hit for user %s", row.id)
        fallback = profile_template(facts)
        fallback_key = cache_key(facts, TEMPLATE_PROVIDER, TEMPLATE_MODEL)
        _store(
            session,
            key=fallback_key,
            subject_type="profile",
            subject_id=row.id,
            facts=facts.model_dump(mode="json"),
            provider=TEMPLATE_PROVIDER,
            model=TEMPLATE_MODEL,
            text=fallback.model_dump(mode="json"),
            validated=True,
            used_fallback=True,
        )
        return _profile_explanation(fallback, used_fallback=True, validated=True, cached=False)

    system, user_prompt = build_profile_prompt(facts)
    text, validated, error = _try_profile_text(llm, system, user_prompt, facts)
    if text is None:
        logger.info("coach profile fallback for user %s: %s", row.id, error)
        fallback = profile_template(facts)
        _store(
            session,
            key=key,
            subject_type="profile",
            subject_id=row.id,
            facts=facts.model_dump(mode="json"),
            provider=provider,
            model=model,
            text=fallback.model_dump(mode="json"),
            validated=False,
            used_fallback=True,
        )
        return _profile_explanation(fallback, used_fallback=True, validated=False, cached=False)

    _store(
        session,
        key=key,
        subject_type="profile",
        subject_id=row.id,
        facts=facts.model_dump(mode="json"),
        provider=provider,
        model=model,
        text=text.model_dump(mode="json"),
        validated=validated,
        used_fallback=False,
    )
    return _profile_explanation(text, used_fallback=False, validated=True, cached=False)


def cache_key(facts: MoveFacts | ProfileFacts, provider: str, model: str) -> str:
    payload = json.dumps(
        facts.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    identity = f"{provider}:{model}"
    return hashlib.sha256(f"{payload}{PROMPT_VERSION}{identity}".encode()).hexdigest()


def _identity(client: LLMClient | None) -> tuple[str, str]:
    if client is None:
        return TEMPLATE_PROVIDER, TEMPLATE_MODEL
    return str(getattr(client, "provider", "custom")), str(
        getattr(client, "model", settings.coach_model)
    )


def _try_move_text(
    llm: LLMClient, system: str, user: str, facts: MoveFacts
) -> tuple[CoachText | None, bool, str | None]:
    error: str | None = None
    for attempt in range(MAX_LLM_ATTEMPTS):
        try:
            raw = llm.complete(system, user)
        except Exception as exc:  # network/provider failures must not break the page
            error = f"llm error: {exc}"
            continue
        try:
            text = CoachText.model_validate_json(raw)
        except ValidationError as exc:
            error = f"invalid json: {exc.errors()[:1]}"
            continue
        violations = validate_move_text(text, facts)
        if not violations:
            return text, True, None
        error = "; ".join(violations)
        logger.info("coach output rejected (attempt %s): %s", attempt + 1, error)
    return None, False, error


def _try_profile_text(
    llm: LLMClient, system: str, user: str, facts: ProfileFacts
) -> tuple[ProfileText | None, bool, str | None]:
    error: str | None = None
    for attempt in range(MAX_LLM_ATTEMPTS):
        try:
            raw = llm.complete(system, user)
        except Exception as exc:
            error = f"llm error: {exc}"
            continue
        try:
            text = ProfileText.model_validate_json(raw)
        except ValidationError as exc:
            error = f"invalid json: {exc.errors()[:1]}"
            continue
        violations = validate_profile_text(text, facts)
        if not violations:
            return text, True, None
        error = "; ".join(violations)
        logger.info("coach profile rejected (attempt %s): %s", attempt + 1, error)
    return None, False, error


def _load_cached(session: Session, key: str) -> CoachExplanationRow | None:
    return session.scalar(select(CoachExplanationRow).where(CoachExplanationRow.cache_key == key))


def _store(
    session: Session,
    *,
    key: str,
    subject_type: str,
    subject_id: int,
    facts: dict[str, Any],
    provider: str,
    model: str,
    text: dict[str, Any],
    validated: bool,
    used_fallback: bool,
) -> None:
    session.add(
        CoachExplanationRow(
            cache_key=key,
            subject_type=subject_type,
            subject_id=subject_id,
            facts=facts,
            prompt_version=PROMPT_VERSION,
            provider=provider,
            model=model,
            text=text,
            validated=validated,
            used_fallback=used_fallback,
        )
    )
    session.flush()


def _move_explanation(
    text: CoachText,
    *,
    used_fallback: bool,
    validated: bool,
    cached: bool,
) -> CoachExplanation:
    return CoachExplanation(
        headline=text.headline,
        what_happened=text.what_happened,
        what_was_better=text.what_was_better,
        lesson=text.lesson,
        drill_tag=text.drill_tag,
        used_fallback=used_fallback,
        validated=validated,
        cached=cached,
    )


def _profile_explanation(
    text: ProfileText,
    *,
    used_fallback: bool,
    validated: bool,
    cached: bool,
) -> CoachExplanation:
    priority = text.priorities[0] if text.priorities else None
    next_steps = "; ".join(f"{item.title}: {item.why}" for item in text.priorities[1:])
    better = next_steps or (priority.why if priority else "Review your analysed games.")
    return CoachExplanation(
        headline=priority.title if priority else "Your training priorities",
        what_happened=text.summary,
        what_was_better=better,
        lesson=priority.practice if priority else "Review a small set of games carefully.",
        drill_tag=None,
        used_fallback=used_fallback,
        validated=validated,
        cached=cached,
    )


def _user_id(session: Session, move: Move) -> int:
    game = session.get(Game, move.game_id)
    return game.user_id if game is not None else 0


__all__ = ["RateLimiter", "cache_key", "explain_move", "explain_profile"]
