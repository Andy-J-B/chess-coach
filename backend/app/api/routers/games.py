"""Single-game detail (docs/07 §B)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.schemas import GameDetail
from app.api.serialize import game_detail
from app.core.errors import NotFound
from app.db.models import Game
from app.db.session import get_session

router = APIRouter(tags=["games"])


@router.get("/games/{game_id}", response_model=GameDetail)
def get_game(game_id: int, session: Session = Depends(get_session)) -> GameDetail:
    game = session.get(Game, game_id)
    if game is None:
        raise NotFound(f"game {game_id} not found")
    return game_detail(game)
