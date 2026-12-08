"""Deterministic output validation for LLM coach text (docs/06 §4)."""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field

from app.coach.facts import MoveFacts, ProfileFacts

SAN_PATTERN = re.compile(
    r"\b(?:O-O-O|O-O|[KQRBN][a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?[+#]?"
    r"|[a-h]x[a-h][1-8](?:=[QRBN])?[+#]?"
    r"|[a-h][1-8](?:=[QRBN])?[+#]?)\b"
)
PERCENT_PATTERN = re.compile(r"(-?\d+(?:\.\d+)?)\s*%")
CP_PATTERN = re.compile(r"(-?\d+(?:\.\d+)?)\s*(cp|centipawns?|pawns?)\b", re.IGNORECASE)

MOTIF_WORDS = {
    "fork": ("fork",),
    "pin": ("pin", "pinned", "pinning"),
    "skewer": ("skewer", "skewered"),
    "back rank": ("back rank", "back-rank", "backrank"),
    "discovered": ("discovered",),
    "mate": ("mate", "checkmate"),
}

CP_TOLERANCE = 0.1
PERCENT_TOLERANCE = 1.5
MAX_PRIORITIES = 3


class CoachText(BaseModel):
    model_config = ConfigDict(extra="forbid")

    headline: str
    what_happened: str
    what_was_better: str
    lesson: str
    drill_tag: str | None = None

    def fields(self) -> list[str]:
        return [self.headline, self.what_happened, self.what_was_better, self.lesson]


class Priority(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    why: str
    practice: str


class ProfileText(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    priorities: list[Priority] = Field(default_factory=list)

    def fields(self) -> list[str]:
        values = [self.summary]
        for priority in self.priorities:
            values.extend([priority.title, priority.why, priority.practice])
        return values


def validate_move_text(text: CoachText, facts: MoveFacts) -> list[str]:
    violations: list[str] = []
    fields = text.fields()

    allowed_san = {_norm_san(token) for token in facts.allowed_san_tokens}
    allowed_san.discard("")
    for field in fields:
        for token in SAN_PATTERN.findall(field):
            if _norm_san(token) not in allowed_san:
                violations.append(f"unknown SAN move: {token}")

    percentages = [facts.win_pct_before, facts.win_pct_after, facts.win_loss]
    for field in fields:
        for raw in PERCENT_PATTERN.findall(field):
            value = float(raw)
            if not any(abs(value - allowed) <= PERCENT_TOLERANCE for allowed in percentages):
                violations.append(f"percentage not in facts: {raw}%")

    allowed_cp = [
        value
        for value in (facts.eval_before_user_pov_cp, facts.eval_after_user_pov_cp)
        if value is not None
    ]
    allowed_pawns = [
        *([value / 100.0 for value in allowed_cp]),
        float(facts.material_balance_before),
        *(
            [float(facts.material_balance_after_best_line)]
            if facts.material_balance_after_best_line is not None
            else []
        ),
    ]
    for field in fields:
        for raw, unit in CP_PATTERN.findall(field):
            value = float(raw)
            candidates = allowed_pawns if unit.lower().startswith("pawn") else allowed_cp
            if not any(abs(value - allowed) <= CP_TOLERANCE for allowed in candidates):
                violations.append(f"evaluation number not in facts: {raw} {unit}")

    allowed_motifs = _allowed_motifs(facts)
    lowered = " ".join(fields).lower()
    for motif, words in MOTIF_WORDS.items():
        if motif in allowed_motifs:
            continue
        if any(re.search(rf"\b{re.escape(word)}\b", lowered) for word in words):
            violations.append(f"motif not in facts: {motif}")

    known_tags = {tag.tag for tag in facts.tags}
    if text.drill_tag is not None and text.drill_tag not in known_tags:
        violations.append(f"drill_tag not in facts: {text.drill_tag}")

    return violations


def validate_profile_text(text: ProfileText, facts: ProfileFacts) -> list[str]:
    violations: list[str] = []
    if len(text.priorities) > MAX_PRIORITIES:
        violations.append(f"too many priorities: {len(text.priorities)}")
    if not text.summary.strip():
        violations.append("empty summary")
    if facts.top_weaknesses and not text.priorities:
        violations.append("missing priorities")

    allowed_san = {_norm_san(example.played_san) for example in facts.example_positions} | {
        _norm_san(example.best_san or "") for example in facts.example_positions
    }
    allowed_san.discard("")
    for field in text.fields():
        for token in SAN_PATTERN.findall(field):
            if _norm_san(token) not in allowed_san:
                violations.append(f"unknown SAN move: {token}")

    known_motifs = set()
    for item in facts.top_weaknesses:
        key = item.key.split(":")[-1]
        for motif in MOTIF_WORDS:
            if motif.replace(" ", "_") in key or motif in key:
                known_motifs.add(motif)
    lowered = " ".join(text.fields()).lower()
    for motif, words in MOTIF_WORDS.items():
        if motif in known_motifs:
            continue
        if any(re.search(rf"\b{re.escape(word)}\b", lowered) for word in words):
            violations.append(f"motif not in facts: {motif}")
    return violations


def _allowed_motifs(facts: MoveFacts) -> set[str]:
    allowed: set[str] = set()
    for tag in facts.tags:
        name = tag.tag
        for motif in MOTIF_WORDS:
            if motif.replace(" ", "_") in name:
                allowed.add(motif)
    mating_lines = [*facts.best_line_san, *facts.refutation_line_san, facts.best_san]
    if any(line.endswith("#") for line in mating_lines if line):
        allowed.add("mate")
    return allowed


def _norm_san(token: str) -> str:
    return token.strip().rstrip("+#!?").replace("0-0-0", "O-O-O").replace("0-0", "O-O")


__all__ = [
    "CoachText",
    "Priority",
    "ProfileText",
    "validate_move_text",
    "validate_profile_text",
]
