"""HTTP contract tests for the opening theory trainer."""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.integration


async def test_openings_catalog_and_trainer_flow(api) -> None:
    client, _ = api
    catalog = await client.get("/api/openings")
    assert catalog.status_code == 200
    items = catalog.json()["items"]
    assert len(items) >= 10
    caro = next(item for item in items if item["id"] == "caro-kann")
    assert caro["name"] == "Caro-Kann Defense"
    assert caro["eco"] == "B10"
    assert caro["line_count"] == len(caro["variations"]) >= 4

    started = await client.post("/api/openings/caro-kann/start", json={"player_color": "black"})
    assert started.status_code == 200
    state = started.json()
    assert state["history_uci"] == ["e2e4"]
    assert state["history_san"] == ["e4"]
    assert state["side_to_move"] == "black"
    assert state["status"] == "your_move"
    assert state["last_move"] == {"uci": "e2e4", "san": "e4"}
    assert state["line_name"] == "Caro-Kann Defense"

    rejected = await client.post(
        "/api/openings/caro-kann/moves",
        json={
            "player_color": "black",
            "history_uci": state["history_uci"],
            "move_uci": "e7e5",
        },
    )
    assert rejected.status_code == 200
    rejected_body = rejected.json()
    assert rejected_body["accepted"] is False
    assert "not in the Caro-Kann Defense book" in rejected_body["feedback"]
    assert rejected_body["state"] == state
    assert rejected_body["attempted_move"] == {"uci": "e7e5", "san": "e5"}

    accepted = await client.post(
        "/api/openings/caro-kann/moves",
        json={
            "player_color": "black",
            "history_uci": state["history_uci"],
            "move_uci": "c7c6",
        },
    )
    assert accepted.status_code == 200
    accepted_body = accepted.json()
    assert accepted_body["accepted"] is True
    assert accepted_body["attempted_move"] is None
    after = accepted_body["state"]
    assert after["history_uci"][:2] == ["e2e4", "c7c6"]
    assert len(after["history_uci"]) == 3
    assert after["last_move"]["san"] in {"d4", "Nf3"}
    assert after["side_to_move"] == "black"

    hint = await client.post(
        "/api/openings/caro-kann/hint",
        json={"player_color": "black", "history_uci": after["history_uci"]},
    )
    assert hint.status_code == 200
    assert hint.json()["moves"] == [{"uci": "d7d5", "san": "d5"}]

    next_move = await client.post(
        "/api/openings/caro-kann/moves",
        json={
            "player_color": "black",
            "history_uci": after["history_uci"],
            "move_uci": "d7d5",
        },
    )
    assert next_move.status_code == 200
    assert next_move.json()["accepted"] is True
    assert next_move.json()["state"]["history_uci"][:4] == [
        "e2e4",
        "c7c6",
        "d2d4" if after["last_move"]["uci"] == "d2d4" else "g1f3",
        "d7d5",
    ]


async def test_opening_errors_and_avoided_reply(api) -> None:
    client, _ = api

    missing = await client.post(
        "/api/openings/not-an-opening/start", json={"player_color": "white"}
    )
    assert missing.status_code == 404
    assert missing.json()["code"] == "not_found"

    missing_move = await client.post(
        "/api/openings/not-an-opening/moves",
        json={"player_color": "white", "history_uci": [], "move_uci": "e2e4"},
    )
    assert missing_move.status_code == 404

    missing_hint = await client.post(
        "/api/openings/not-an-opening/hint",
        json={"player_color": "white", "history_uci": []},
    )
    assert missing_hint.status_code == 404

    illegal = await client.post(
        "/api/openings/caro-kann/moves",
        json={"player_color": "black", "history_uci": ["e2e4"], "move_uci": "e2e4"},
    )
    assert illegal.status_code == 422
    assert illegal.json()["code"] == "validation_failed"

    bad_history = await client.post(
        "/api/openings/caro-kann/moves",
        json={"player_color": "black", "history_uci": ["e2e5"], "move_uci": "c7c6"},
    )
    assert bad_history.status_code == 422

    wrong_turn = await client.post(
        "/api/openings/caro-kann/hint",
        json={"player_color": "black", "history_uci": []},
    )
    assert wrong_turn.status_code == 422

    started = await client.post("/api/openings/caro-kann/start", json={"player_color": "black"})
    state = started.json()
    without_avoid = await client.post(
        "/api/openings/caro-kann/moves",
        json={
            "player_color": "black",
            "history_uci": state["history_uci"],
            "move_uci": "c7c6",
        },
    )
    first_reply = without_avoid.json()["state"]["last_move"]["uci"]
    avoided = await client.post(
        "/api/openings/caro-kann/moves",
        json={
            "player_color": "black",
            "history_uci": state["history_uci"],
            "move_uci": "c7c6",
            "avoid_uci": first_reply,
        },
    )
    assert avoided.status_code == 200
    assert avoided.json()["state"]["last_move"]["uci"] != first_reply
