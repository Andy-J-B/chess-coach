"""Map ranked weaknesses onto the drills that practise them (docs/05).

A weakness key is not always a tactical motif. Opening, endgame, time and
conversion weaknesses need different scenario types and theme tags, so this
module is the single deterministic translation between ``WeaknessItem`` keys,
candidate moves and stored scenarios.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.core.types import WeaknessItem
from app.db.models import Move

CATEGORIES = {"tactic", "opening", "endgame", "time", "conversion"}


@dataclass(frozen=True)
class Focus:
    """A weakness key translated into drill-selection criteria."""

    key: str
    category: str
    label: str
    tags: frozenset[str] = frozenset()
    motifs: frozenset[str] = frozenset()
    role: str | None = None
    eco: str | None = None
    color: str | None = None
    endgame_type: str | None = None


def focus_for_item(item: WeaknessItem) -> Focus:
    return focus_from_key(item.key, category=item.category)


def focus_from_key(key: str, category: str | None = None) -> Focus:
    """Parse a weakness key into a :class:`Focus` without touching the DB."""

    resolved = category if category in CATEGORIES else _category_from_prefix(key)
    if resolved == "opening":
        parts = key.split(":")
        eco = parts[1].upper() if len(parts) > 1 and parts[1] else None
        color = parts[2].lower() if len(parts) > 2 and parts[2] in {"white", "black"} else None
        label = f"opening {eco}" if eco else "openings"
        if color:
            label = f"{label} as {color}"
        return Focus(
            key=key,
            category="opening",
            label=label,
            tags=frozenset({"opening_deviation"}),
            eco=eco,
            color=color,
        )

    if resolved == "endgame":
        endgame = key.split(":", 1)[1] if ":" in key else ""
        label = f"{endgame.replace('_', ' ')} endings" if endgame else "endgame technique"
        return Focus(
            key=key,
            category="endgame",
            label=label,
            tags=frozenset({"failed_conversion", "failed_to_hold"}),
            endgame_type=endgame or None,
        )

    if resolved == "time":
        return Focus(
            key=key,
            category="time",
            label="time trouble",
            tags=frozenset({"time_trouble"}),
        )

    if resolved == "conversion":
        return Focus(
            key=key,
            category="conversion",
            label="converting won positions",
            tags=frozenset({"lost_won_position", "failed_conversion"}),
        )

    raw = key.split(":", 1)[1] if ":" in key else key
    role = None
    if raw.startswith("missed_"):
        role = "missed_opportunity"
    elif raw.startswith("allowed_"):
        role = "mistake_cause"
    motif = raw.removeprefix("missed_").removeprefix("allowed_")
    label = motif.replace("_", " ")
    return Focus(
        key=key,
        category="tactic",
        label=label,
        tags=frozenset({motif}),
        motifs=frozenset({motif}),
        role=role,
    )


def focus_tag_names(focus: Focus) -> frozenset[str]:
    """Move-tag names that can satisfy a focus, used to narrow candidate SQL."""

    return frozenset(focus.tags | focus.motifs)


def matches_move(move: Move, focus: Focus) -> bool:
    """Whether a user move is an example of the focused weakness."""

    if focus.category == "tactic":
        return any(
            tag.tag in focus.motifs and (focus.role is None or tag.role == focus.role)
            for tag in move.tags
        )

    if focus.category == "opening":
        game = move.game
        if focus.color and game is not None and game.user_color != focus.color:
            return False
        for tag in move.tags:
            if tag.tag != "opening_deviation":
                continue
            if focus.eco is None:
                return True
            eco = str(tag.details.get("eco") or "")
            if not eco and game is not None and game.eco:
                eco = game.eco
            if eco.upper() == focus.eco:
                return True
        return False

    if focus.category == "endgame":
        if not any(tag.tag in focus.tags for tag in move.tags):
            return False
        if focus.endgame_type:
            game = move.game
            stats = game.stats if game is not None else None
            if stats is not None and stats.endgame_type:
                return stats.endgame_type == focus.endgame_type
        return True

    return any(tag.tag in focus.tags for tag in move.tags)


def matches_scenario(scenario_type: str, theme_tags: list[str], focus: Focus) -> bool:
    """Whether a persisted scenario practises the focused weakness."""

    tags = set(theme_tags)
    if focus.category == "tactic":
        return focus.key in tags or bool(focus.motifs & tags)

    if focus.category == "opening":
        if scenario_type != "opening_repair":
            return False
        if focus.eco is None:
            return True
        return any(tag.upper() == focus.eco for tag in tags)

    if focus.category == "endgame":
        if scenario_type != "endgame_drill":
            return False
        if focus.endgame_type is None:
            return True
        return focus.endgame_type in tags

    if focus.category == "time":
        return "time_trouble" in tags

    if focus.category == "conversion":
        return "lost_won_position" in tags or "failed_conversion" in tags

    return False


def _category_from_prefix(key: str) -> str:
    prefix = key.split(":", 1)[0]
    return prefix if prefix in CATEGORIES else "tactic"


__all__ = [
    "Focus",
    "focus_for_item",
    "focus_from_key",
    "focus_tag_names",
    "matches_move",
    "matches_scenario",
]
