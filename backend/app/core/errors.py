"""Typed application errors mapped to RFC 7807-style API responses."""

from __future__ import annotations


class AppError(Exception):
    status_code: int = 500
    code: str = "internal_error"
    title: str = "Internal error"

    def __init__(self, detail: str | None = None) -> None:
        self.detail = detail or self.title
        super().__init__(self.detail)


class UserNotFound(AppError):
    status_code = 404
    code = "user_not_found"
    title = "Chess.com user not found"


class UserNotSynced(AppError):
    status_code = 404
    code = "user_not_synced"
    title = "User has not been synced yet"


class NotFound(AppError):
    status_code = 404
    code = "not_found"
    title = "Resource not found"


class ValidationFailed(AppError):
    status_code = 422
    code = "validation_failed"
    title = "Validation failed"


class RateLimited(AppError):
    status_code = 429
    code = "rate_limited"
    title = "Rate limited"


class EngineUnavailable(AppError):
    status_code = 503
    code = "engine_unavailable"
    title = "Stockfish is unavailable"


class LLMUnavailable(AppError):
    status_code = 503
    code = "llm_unavailable"
    title = "Coach LLM is unavailable"
