"""Grounded move explanations (docs/07 §B, docs/06)."""

from __future__ import annotations

import importlib

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.fallbacks import move_explanation
from app.core.errors import NotFound
from app.core.types import CoachExplanation
from app.db.models import Move
from app.db.session import get_session

router = APIRouter(tags=["moves"])


@router.get("/moves/{move_id}/explanation", response_model=CoachExplanation)
def explain(move_id: int, session: Session = Depends(get_session)) -> CoachExplanation:
    move = session.get(Move, move_id)
    if move is None:
        raise NotFound(f"move {move_id} not found")
    try:
        module = importlib.import_module("app.coach.explainer")
    except ImportError:
        module = None
    explain_move = getattr(module, "explain_move", None) if module is not None else None
    if explain_move is not None:
        result = explain_move(session, move)
        return (
            result
            if isinstance(result, CoachExplanation)
            else CoachExplanation.model_validate(result)
        )
    return move_explanation(session, move)
