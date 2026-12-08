"""Grounded AI coach: facts, prompts, validation, fallbacks and caching (docs/06)."""

from app.coach.facts import MoveFacts, ProfileFacts, build_move_facts, build_profile_facts
from app.coach.service import explain_move, explain_profile
from app.coach.templates import move_template, profile_template
from app.coach.validator import (
    CoachText,
    ProfileText,
    validate_move_text,
    validate_profile_text,
)

__all__ = [
    "CoachText",
    "MoveFacts",
    "ProfileFacts",
    "ProfileText",
    "build_move_facts",
    "build_profile_facts",
    "explain_move",
    "explain_profile",
    "move_template",
    "profile_template",
    "validate_move_text",
    "validate_profile_text",
]
