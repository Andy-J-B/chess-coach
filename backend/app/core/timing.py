"""Structured timing for background jobs.

Instrumentation is intentionally dependency-free and context-local: call
``timed("name")`` or ``incr("name")`` anywhere in the call stack and it records
into the collector installed by ``collect()``. Without a collector both are
no-ops, so library code and tests can stay unchanged.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from time import perf_counter
from typing import Any

logger = logging.getLogger(__name__)


class Timings:
    """Accumulated durations, counters and metadata for one job."""

    def __init__(self) -> None:
        self._durations: dict[str, float] = {}
        self._counts: dict[str, int] = {}
        self._meta: dict[str, Any] = {}

    def add(self, name: str, seconds: float) -> None:
        self._durations[name] = self._durations.get(name, 0.0) + max(0.0, seconds)

    def count(self, name: str, amount: int = 1) -> None:
        self._counts[name] = self._counts.get(name, 0) + int(amount)

    def set(self, key: str, value: Any) -> None:
        self._meta[key] = value

    def as_dict(self) -> dict[str, Any]:
        return {
            "durations_s": {
                name: round(seconds, 3) for name, seconds in sorted(self._durations.items())
            },
            "counts": dict(sorted(self._counts.items())),
            "meta": dict(sorted(self._meta.items())),
        }

    def summary(self) -> str:
        return json.dumps(self.as_dict(), sort_keys=True, default=str)


_COLLECTOR: ContextVar[Timings | None] = ContextVar("job_timings", default=None)


@contextmanager
def collect(timings: Timings | None = None) -> Iterator[Timings]:
    """Install a collector for the duration of the block.

    Nested calls with no explicit collector reuse the active one, so the
    pipeline and worker can both call ``collect()`` without losing data.
    """

    existing = _COLLECTOR.get()
    if timings is None and existing is not None:
        yield existing
        return
    target = timings or Timings()
    token = _COLLECTOR.set(target)
    try:
        yield target
    finally:
        _COLLECTOR.reset(token)


@contextmanager
def timed(name: str) -> Iterator[None]:
    """Record wall-clock time for the block into the active collector."""

    start = perf_counter()
    try:
        yield
    finally:
        collector = _COLLECTOR.get()
        if collector is not None:
            collector.add(name, perf_counter() - start)


def incr(name: str, amount: int = 1) -> None:
    """Increment a counter on the active collector."""

    collector = _COLLECTOR.get()
    if collector is not None:
        collector.count(name, amount)


def set_meta(key: str, value: Any) -> None:
    """Attach metadata to the active collector."""

    collector = _COLLECTOR.get()
    if collector is not None:
        collector.set(key, value)


def current() -> Timings | None:
    return _COLLECTOR.get()
