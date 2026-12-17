"""Stockfish pool with one engine per worker thread (docs/02 §2.2).

python-chess engines are not thread-safe, so each worker thread owns exactly
one `SimpleEngine`. A thread pool keeps process startup (and `spawn` on macOS)
out of the hot path while still running several engines concurrently.
"""

from __future__ import annotations

import atexit
import contextlib
import shutil
import threading
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Protocol

import chess
import chess.engine

from app.core.config import AnalysisConfig, settings
from app.core.errors import EngineUnavailable
from app.core.timing import incr, timed
from app.core.types import EngineLine, EvalScore
from app.core.winprob import mate_to_cp

EngineTask = tuple[
    str, int, int, str, int, int, bool
]  # fen, depth, multipv, path, threads, hash, fresh

_ENGINES: dict[tuple[int, str, int, int], chess.engine.SimpleEngine] = {}
_ENGINE_LOCK = threading.Lock()
_VERSION_CACHE: dict[str, str] = {}


class EngineLike(Protocol):
    @property
    def version(self) -> str: ...

    def analyse(self, fen: str, depth: int, multipv: int) -> list[EngineLine]: ...


def _engine_key(path: str, threads: int, hash_mb: int) -> tuple[int, str, int, int]:
    return threading.get_ident(), path, threads, hash_mb


def _get_engine(path: str, threads: int, hash_mb: int) -> chess.engine.SimpleEngine:
    key = _engine_key(path, threads, hash_mb)
    engine = _ENGINES.get(key)
    if engine is None:
        engine = chess.engine.SimpleEngine.popen_uci(path)
        engine.configure({"Threads": threads, "Hash": hash_mb})
        _ENGINES[key] = engine
    return engine


def _close_all() -> None:
    with _ENGINE_LOCK:
        engines = list(_ENGINES.values())
        _ENGINES.clear()
    for engine in engines:
        with contextlib.suppress(Exception):
            engine.quit()


atexit.register(_close_all)


def _worker_analyse(task: EngineTask) -> list[EngineLine]:
    fen, depth, multipv, path, threads, hash_mb, fresh = task
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            engine = _get_engine(path, threads, hash_mb)
            if fresh:
                engine.configure({"Clear Hash": None})
            infos = engine.analyse(
                chess.Board(fen),
                chess.engine.Limit(depth=depth),
                multipv=multipv,
            )
            if isinstance(infos, dict):
                infos = [infos]
            return [_info_to_line(info, rank) for rank, info in enumerate(infos, start=1)]
        except chess.engine.EngineTerminatedError as exc:  # restart on crash
            last_error = exc
            key = _engine_key(path, threads, hash_mb)
            stale: chess.engine.SimpleEngine | None = None
            with contextlib.suppress(KeyError):
                stale = _ENGINES.pop(key)
            if stale is not None:
                with contextlib.suppress(Exception):
                    stale.close()
            if attempt == 1:
                raise
    raise RuntimeError(f"engine failed: {last_error}")


def _info_to_line(info: Mapping[str, object], rank: int) -> EngineLine:
    score = info.get("score")
    if not isinstance(score, chess.engine.PovScore):
        return EngineLine(rank=rank, score=EvalScore(cp=0), pv_uci=[])
    white = score.white()
    pv = info.get("pv", [])
    pv_uci = [move.uci() for move in pv] if isinstance(pv, list) else []
    if white.is_mate():
        mate = white.mate()
        return EngineLine(rank=rank, score=EvalScore(cp=mate_to_cp(mate), mate=mate), pv_uci=pv_uci)
    return EngineLine(rank=rank, score=EvalScore(cp=int(white.score() or 0)), pv_uci=pv_uci)


def _probe_version(path: str) -> str:
    cached = _VERSION_CACHE.get(path)
    if cached:
        return cached
    if not (shutil.which(path) or Path(path).exists()):
        raise EngineUnavailable(f"Stockfish binary not found at {path!r}")
    engine = chess.engine.SimpleEngine.popen_uci(path)
    try:
        version = str(engine.id.get("name", "unknown"))
    finally:
        engine.quit()
    _VERSION_CACHE[path] = version
    return version


class EnginePool:
    """Thread-safe pool; results are deterministic for fixed depth/threads/MultiPV."""

    def __init__(self, config: AnalysisConfig | None = None, *, path: str | None = None) -> None:
        self.config = config or settings.analysis
        self.path = path or settings.stockfish_path
        self._executor: ThreadPoolExecutor | None = None
        self._version: str | None = None
        self.analysis_calls = 0

    def _ensure_available(self) -> None:
        if not (shutil.which(self.path) or Path(self.path).exists()):
            raise EngineUnavailable(
                f"Stockfish binary not found at {self.path!r}. "
                "Install Stockfish or set STOCKFISH_PATH."
            )

    def _ensure_executor(self) -> ThreadPoolExecutor:
        self._ensure_available()
        if self._executor is None:
            self._executor = ThreadPoolExecutor(
                max_workers=max(1, self.config.pool_size),
                thread_name_prefix="stockfish",
            )
        return self._executor

    @property
    def version(self) -> str:
        if self._version is None:
            self._ensure_available()
            self._version = _probe_version(self.path)
        return self._version

    def analyse(
        self, fen: str, depth: int, multipv: int, *, fresh: bool = False
    ) -> list[EngineLine]:
        return self._analyse_many([(fen, depth, multipv)], fresh=fresh)[0]

    def analyse_many(self, requests: list[tuple[str, int, int]]) -> list[list[EngineLine]]:
        return self._analyse_many(requests, fresh=False)

    def _analyse_many(
        self, requests: list[tuple[str, int, int]], *, fresh: bool
    ) -> list[list[EngineLine]]:
        if not requests:
            return []
        executor = self._ensure_executor()
        tasks: list[EngineTask] = [
            (fen, depth, multipv, self.path, self.config.threads, self.config.hash_mb, fresh)
            for fen, depth, multipv in requests
        ]
        self.analysis_calls += len(tasks)
        incr("engine.batches")
        incr("engine.positions", len(tasks))
        with timed("engine.batch"):
            return list(executor.map(_worker_analyse, tasks))

    def close(self) -> None:
        if self._executor is not None:
            self._executor.shutdown(wait=True, cancel_futures=True)
            self._executor = None
        _close_all()

    def __enter__(self) -> EnginePool:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
