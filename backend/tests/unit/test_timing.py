"""Structured job timing collector."""

from __future__ import annotations

import json

from app.core.timing import Timings, collect, current, incr, set_meta, timed


def test_timed_records_durations_and_counts() -> None:
    timings = Timings()
    with collect(timings):
        with timed("stage.analysis"):
            pass
        incr("analysis.games", 3)
        set_meta("engine.depth", 16)

    data = timings.as_dict()
    assert data["durations_s"]["stage.analysis"] >= 0.0
    assert data["counts"]["analysis.games"] == 3
    assert data["meta"]["engine.depth"] == 16


def test_timed_is_noop_without_a_collector() -> None:
    assert current() is None
    with timed("stage.analysis"):
        pass
    incr("analysis.games")


def test_nested_collect_reuses_the_active_collector() -> None:
    timings = Timings()
    with collect(timings):
        with collect() as nested:
            with timed("nested.work"):
                pass
        assert nested is timings
    assert "nested.work" in timings.as_dict()["durations_s"]


def test_summary_is_json() -> None:
    timings = Timings()
    with collect(timings):
        with timed("work"):
            pass
        incr("items", 2)
        set_meta("kind", "sync_user")
    payload = json.loads(timings.summary())
    assert payload["counts"]["items"] == 2
    assert payload["meta"]["kind"] == "sync_user"
