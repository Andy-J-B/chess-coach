"""Interactive drills (docs/07 §B, docs/05)."""

from __future__ import annotations

import importlib

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.fallbacks import evaluate_attempt, persist_attempt
from app.api.routers.users import _public_scenario
from app.api.schemas import AttemptRequest, AttemptResult, HintResponse, ScenarioPublic
from app.core.errors import NotFound, ValidationFailed
from app.db.models import Scenario
from app.db.session import get_session

router = APIRouter(tags=["scenarios"])


@router.get("/scenarios/{scenario_id}", response_model=ScenarioPublic)
def get_scenario(scenario_id: int, session: Session = Depends(get_session)) -> ScenarioPublic:
    scenario = session.get(Scenario, scenario_id)
    if scenario is None:
        raise NotFound(f"scenario {scenario_id} not found")
    return _public_scenario(scenario)


@router.post("/scenarios/{scenario_id}/attempts", response_model=AttemptResult)
def submit_attempt(
    scenario_id: int,
    body: AttemptRequest,
    session: Session = Depends(get_session),
) -> AttemptResult:
    scenario = session.get(Scenario, scenario_id)
    if scenario is None:
        raise NotFound(f"scenario {scenario_id} not found")
    if not body.moves_uci and not body.reveal:
        raise ValidationFailed("moves_uci must contain at least one move")
    result = _evaluate(session, scenario, body)
    persist_attempt(session, scenario, body.moves_uci, body.time_ms, result)
    session.flush()
    return result


@router.get("/scenarios/{scenario_id}/hint", response_model=HintResponse)
def get_hint(
    scenario_id: int,
    level: int = Query(default=1, ge=1, le=2),
    session: Session = Depends(get_session),
) -> HintResponse:
    scenario = session.get(Scenario, scenario_id)
    if scenario is None:
        raise NotFound(f"scenario {scenario_id} not found")
    hint = (scenario.hint or {}).get(f"level{level}") or (scenario.hint or {}).get("level1")
    if not hint:
        raise NotFound("no hint available for this scenario")
    return HintResponse(hint=str(hint))


def _evaluate(session: Session, scenario: Scenario, body: AttemptRequest) -> AttemptResult:
    try:
        module = importlib.import_module("app.scenarios.service")
    except ImportError:
        module = None
    evaluate = getattr(module, "evaluate_attempt", None) if module is not None else None
    if evaluate is not None:
        result = evaluate(
            session,
            scenario,
            body.moves_uci,
            time_ms=body.time_ms,
            reveal=body.reveal,
        )
        return result if isinstance(result, AttemptResult) else AttemptResult.model_validate(result)
    return evaluate_attempt(
        session,
        scenario,
        body.moves_uci,
        time_ms=body.time_ms,
        reveal=body.reveal,
    )


__all__ = ["router"]
