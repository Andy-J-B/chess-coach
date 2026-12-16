"""Application configuration.

All tunable analysis thresholds live here (see docs/09 §9.2). Environment
variables are read case-insensitively from the process environment / `.env`.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent


def _default_pool_size() -> int:
    """Parallel Stockfish processes: half the cores, capped at 4.

    Each engine is single-threaded (multi-threaded search is non-deterministic),
    so throughput comes from running several engines side by side. A pool of 4
    measured ~3.6x the throughput of 2 on an M1 Pro; larger pools oversubscribe
    the efficiency cores and stop helping.
    """

    return max(1, min(4, (os.cpu_count() or 2) // 2))


class AnalysisConfig(BaseModel):
    """Deterministic analysis knobs (win% thresholds are mover POV)."""

    depth: int = 16
    multipv: int = 2
    threads: int = 1
    hash_mb: int = 128
    pool_size: int = _default_pool_size()
    allow_deeper_cache: bool = False

    # Classification by win% loss, docs/00 §4.
    excellent_max: float = 2.0
    good_max: float = 5.0
    inaccuracy_max: float = 10.0
    mistake_max: float = 20.0

    # Phases, docs/02 §2.5.
    endgame_piece_threshold: int = 6
    endgame_no_queen_threshold: int = 8
    opening_max_ply: int = 20
    opening_min_pieces: int = 14

    # ACPL cap per move.
    acpl_cap_cp: int = 1000

    # Time trouble, docs/03 §4.
    time_trouble_min_ms: int = 30_000
    time_trouble_base_fraction: float = 0.10

    # Scenario validation, docs/05.
    scenario_accepted_win_pct: float = 3.0
    scenario_min_gap_win_pct: float = 10.0
    scenario_max_accepted_moves: int = 3
    scenario_max_abs_cp: int = 800
    scenario_validation_extra_depth: int = 2
    scenario_solution_max_plies: int = 8

    # Weakness aggregation, docs/03.
    weakness_min_occurrences: int = 3
    weakness_top_n: int = 15

    # Scoring, docs/04.
    scoring_window_games: int = 50
    scoring_low_games: int = 20
    scoring_medium_games: int = 50


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR / ".env", BACKEND_DIR.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    database_url: str = "postgresql+psycopg://chess:chess@localhost:5433/chess"
    stockfish_path: str = "stockfish"
    engine_depth: int = 16
    engine_threads: int = 1
    engine_hash_mb: int = 128
    engine_pool_size: int = _default_pool_size()

    chesscom_user_agent: str = (
        "chess-helper/0.1 (https://github.com/Andy-J-B/chess-coach; contact@example.com)"
    )
    chesscom_base_url: str = "https://api.chess.com/pub"
    chesscom_timeout_s: float = 20.0
    chesscom_max_retries: int = 4

    openrouter_api_key: str | None = None
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_site_url: str | None = None
    openrouter_app_name: str = "chess-helper"

    # Backwards-compatible Anthropic settings. OpenRouter is preferred when both
    # keys are present; see app/coach/client.py.
    anthropic_api_key: str | None = None
    coach_model: str = "anthropic/claude-haiku-5.5"
    coach_max_calls_per_hour: int = 30

    frontend_origin: str = "http://localhost:5173"
    log_level: str = "INFO"
    sql_echo: bool = False

    # Job queue, docs/07.
    job_poll_interval_s: float = 1.0
    job_stale_timeout_s: int = 300
    job_max_attempts: int = 3
    sync_rate_limit_per_hour: int = 5
    # Cap analysis per sync so a failed run cannot leave an unbounded backlog.
    # Newest games are analysed first; the rest drain on later syncs. 0 = no cap.
    sync_max_analysis_games: int = 100

    @property
    def analysis(self) -> AnalysisConfig:
        return AnalysisConfig(
            depth=self.engine_depth,
            multipv=2,
            threads=self.engine_threads,
            hash_mb=self.engine_hash_mb,
            pool_size=self.engine_pool_size,
            allow_deeper_cache=self.engine_allow_deeper_cache,
        )

    @property
    def engine_allow_deeper_cache(self) -> bool:
        # Read lazily to keep AnalysisConfig/BaseSettings decoupled.
        import os

        return os.getenv("ENGINE_ALLOW_DEEPER_CACHE", "false").lower() in {"1", "true", "yes"}

    @property
    def llm_enabled(self) -> bool:
        return bool(self.openrouter_api_key or self.anthropic_api_key)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
