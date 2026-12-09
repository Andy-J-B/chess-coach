"""Approximate rating-band baselines with an honest ``estimated`` flag (docs/04)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, cast

from app.scoring.mapping import score_dimension

BASELINES_PATH = Path(__file__).with_name("baselines.json")
TIME_CLASSES = {"all", "bullet", "blitz", "rapid", "daily"}
BandTable = dict[str, dict[str, dict[str, dict[str, float]]]]


@dataclass(frozen=True)
class Baseline:
    metrics: dict[str, float]
    score: float
    source: str
    estimated: bool


@lru_cache(maxsize=1)
def _table() -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(BASELINES_PATH.read_text(encoding="utf-8")))


class Baselines:
    """Static table lookup with rating-band and time-class selection."""

    def __init__(self, table: dict[str, Any] | None = None) -> None:
        self._data = table if table is not None else _table()

    @property
    def source(self) -> str:
        return str(self._data.get("source", "approximate rating-band table"))

    @property
    def estimated(self) -> bool:
        return bool(self._data.get("estimated", True))

    def band(self, rating: float | None) -> str:
        bands = list(cast(BandTable, self._data["bands"]))
        if rating is None:
            return bands[len(bands) // 2]
        for label in bands:
            if label.endswith("+"):
                if rating >= float(label[:-1]):
                    return label
                continue
            low, _, high = label.partition("-")
            if low and high and float(low) <= rating <= float(high):
                return label
        first_low = float(bands[0].partition("-")[0])
        return bands[0] if rating < first_low else bands[-1]

    def get(
        self,
        rating: float | None,
        time_class: str | None,
        dimension: str,
    ) -> Baseline | None:
        band = self.band(rating)
        classes = cast(BandTable, self._data["bands"])[band]
        key = time_class if time_class in TIME_CLASSES else "all"
        metrics = classes.get(key, classes["all"]).get(dimension)
        if metrics is None:
            return None
        values = {name: float(value) for name, value in metrics.items()}
        return Baseline(
            metrics=values,
            score=score_dimension(dimension, values),
            source=self.source,
            estimated=self.estimated,
        )


def get_baseline(rating: float | None, time_class: str | None, dimension: str) -> Baseline | None:
    return Baselines().get(rating, time_class, dimension)
