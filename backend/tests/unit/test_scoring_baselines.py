from __future__ import annotations

import pytest
from app.scoring.baselines import Baselines, get_baseline


def test_band_handles_closed_and_open_ended_ranges() -> None:
    baselines = Baselines()

    assert baselines.band(599) == "600-799"
    assert baselines.band(600) == "600-799"
    assert baselines.band(1500) == "1400-1599"
    assert baselines.band(1999) == "1800-1999"
    assert baselines.band(2000) == "2000+"
    assert baselines.band(2500) == "2000+"


@pytest.mark.parametrize("rating", [0, 599, 600, 1500, 1999, 2000, 2500, 4000])
def test_every_rating_produces_a_band(rating: int) -> None:
    assert Baselines().band(rating)


def test_top_band_has_a_baseline() -> None:
    baseline = get_baseline(2100, "blitz", "tactics")

    assert baseline is not None
    assert baseline.estimated is True
    assert baseline.score >= 0
