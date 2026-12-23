"""FastAPI application factory and composition root (docs/07 §B)."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routers import (
    engine,
    games,
    health,
    jobs,
    moves,
    openings,
    review,
    scenarios,
    users,
)
from app.core.config import settings
from app.core.errors import AppError

logger = logging.getLogger(__name__)


def _problem(
    *,
    status: int,
    title: str,
    detail: object,
    code: str,
) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={
            "type": f"about:blank#{code}",
            "title": title,
            "status": status,
            "detail": detail,
            "code": code,
        },
    )


def create_app() -> FastAPI:
    app = FastAPI(
        title="Chess Helper API",
        version="0.1.0",
        description="Deterministic chess analysis, weakness profiling and grounded coaching.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["ETag"],
    )

    @app.exception_handler(AppError)
    async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
        return _problem(
            status=exc.status_code,
            title=exc.title,
            detail=exc.detail,
            code=exc.code,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        return _problem(
            status=422,
            title="Validation failed",
            detail=exc.errors(),
            code="validation_failed",
        )

    app.include_router(health.router, prefix="/api")
    # Keep the documented probe path working for operators/containers while the
    # canonical API contract and generated client stay under `/api`.
    app.include_router(health.router, include_in_schema=False)
    app.include_router(users.router, prefix="/api")
    app.include_router(jobs.router, prefix="/api")
    app.include_router(games.router, prefix="/api")
    app.include_router(scenarios.router, prefix="/api")
    app.include_router(moves.router, prefix="/api")
    app.include_router(review.router, prefix="/api")
    app.include_router(engine.router, prefix="/api")
    app.include_router(openings.router, prefix="/api")
    return app


app = create_app()
