"""Health probe (docs/07 §B)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.schemas import HealthResponse
from app.core.config import settings
from app.db.session import get_session

router = APIRouter(tags=["health"])


def _stockfish_available() -> bool:
    path = settings.stockfish_path
    if Path(path).is_file():
        return True
    return shutil.which(path) is not None


def _stockfish_responds() -> bool:
    try:
        proc = subprocess.run(
            [settings.stockfish_path],
            input="uci\nquit\n",
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return "uciok" in proc.stdout


@router.get("/health", response_model=HealthResponse, response_model_by_alias=True)
def health(response: Response, session: Session = Depends(get_session)) -> HealthResponse:
    try:
        session.execute(text("select 1"))
        db_ok = True
    except Exception:
        db_ok = False
    stockfish_ok = _stockfish_available() and _stockfish_responds()
    response.headers["Cache-Control"] = "no-store"
    return HealthResponse(
        status="ok" if db_ok and stockfish_ok else "degraded",
        db=db_ok,
        stockfish=stockfish_ok,
    )
