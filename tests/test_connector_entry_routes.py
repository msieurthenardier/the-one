"""Sortie 23 DD11/DD12: the entry write routes.

Library: ``DELETE /connectors/{id}/peers/{peer}``, ``DELETE .../channels/{channel}`` and
``POST .../channels``. Agent page: ``PUT /agents/{name}/connectors`` (switch on and off,
take over with the expected owner, unknown peers 422, unknown channels created, all-or-nothing,
``loc`` on every error).
"""

from __future__ import annotations

import asyncio

import pytest
from httpx import ASGITransport, AsyncClient

from tests._api_app import shared_app
from tests._credential_helpers import auth_headers
from the_one.db.connection import get_connection
from the_one.db.connector_entries import ConnectorEntryRepository

pytestmark = pytest.mark.usefixtures("isolated_db")


@pytest.fixture
async def client():
    async with AsyncClient(
        transport=ASGITransport(app=shared_app()), base_url="http://test", headers=auth_headers()
    ) as c:
        yield c


@pytest.fixture
async def world(client: AsyncClient, monkeypatch):
    """Two stub connectors, agents ``alpha``, ``beta`` and ``gamma``, and some entries."""
    from the_one.config import settings

    monkeypatch.setattr(settings, "dev_mode", True)
    monkeypatch.setenv("THE_ONE_STUB_TEST_ENDPOINT", "1")
    ids = []
    for name in ("C1", "C2"):
        r = await client.post(
            "/api/connectors",
            json={"name": name, "type": "stub", "config": {"enabled": False}, "secrets": {}},
        )
        assert r.status_code == 201, r.text
        ids.append(r.json()["id"])
    for agent in ("alpha", "beta", "gamma"):
        assert (await client.post("/api/agents", json={"name": agent})).status_code == 201
    entries = ConnectorEntryRepository(await get_connection())
    c1, c2 = ids
    await entries.pair_peer(c1, "p-free", None)
    await entries.pair_peer(c1, "p-alpha", "alpha")
    await entries.pair_peer(c1, "p-beta", "beta")
    await entries.add_channel(c1, "ch-free", None)
    await entries.add_channel(c1, "ch-alpha", "alpha", always_listen=False)
    await entries.add_channel(c1, "ch-beta", "beta")
    await entries.pair_peer(c2, "p2-free", None)
    return type("W", (), {"c1": c1, "c2": c2, "entries": entries})


async def _state(client: AsyncClient, cid: str) -> dict:
    got = (await client.get(f"/api/connectors/{cid}")).json()
    return {
        "peers": {p["peer_id"]: p["agent"] for p in got["peers"]},
        "channels": {c["channel_id"]: (c["agent"], c["always_listen"]) for c in got["channels"]},
    }


# ── Library: delete a peer / a channel ──────────────────────────────────


async def test_delete_peer_removes_it_for_every_agent(client, world) -> None:
    r = await client.delete(f"/api/connectors/{world.c1}/peers/p-alpha")
    assert r.status_code == 200
    assert "p-alpha" not in (await _state(client, world.c1))["peers"]


async def test_delete_channel_removes_it_for_every_agent(client, world) -> None:
    r = await client.delete(f"/api/connectors/{world.c1}/channels/ch-beta")
    assert r.status_code == 200
    assert "ch-beta" not in (await _state(client, world.c1))["channels"]


async def test_delete_404s(client, world) -> None:
    assert (await client.delete("/api/connectors/nope/peers/p")).status_code == 404
    assert (await client.delete(f"/api/connectors/{world.c1}/peers/nope")).status_code == 404
    assert (await client.delete(f"/api/connectors/{world.c1}/channels/nope")).status_code == 404
    # the same id on another connector is a different row
    assert (await client.delete(f"/api/connectors/{world.c2}/peers/p-alpha")).status_code == 404


# ── Library: add a channel ──────────────────────────────────────────────


async def test_add_channel_with_no_agent_and_with_an_agent(client, world) -> None:
    r = await client.post(f"/api/connectors/{world.c1}/channels", json={"channel_id": "new-1"})
    assert r.status_code == 201
    assert r.json()["channel_id"] == "new-1" and r.json()["agent"] is None
    r = await client.post(
        f"/api/connectors/{world.c1}/channels", json={"channel_id": "new-2", "agent": "gamma"}
    )
    assert r.status_code == 201 and r.json()["agent"] == "gamma"
    assert r.json()["always_listen"] is True
    state = await _state(client, world.c1)
    assert state["channels"]["new-1"] == (None, True)
    assert state["channels"]["new-2"] == ("gamma", True)


async def test_add_channel_errors(client, world) -> None:
    url = f"/api/connectors/{world.c1}/channels"
    dup = await client.post(url, json={"channel_id": "ch-free"})
    assert dup.status_code == 409
    assert (
        await client.post("/api/connectors/nope/channels", json={"channel_id": "x"})
    ).status_code == 404
    blank = await client.post(url, json={"channel_id": "  "})
    assert blank.status_code == 422 and blank.json()["detail"][0]["loc"] == ["channel_id"]
    unknown = await client.post(url, json={"channel_id": "x", "agent": "no-such"})
    assert unknown.status_code == 422 and unknown.json()["detail"][0]["loc"] == ["agent"]
    for reserved in ("default", "GleepGlorp"):
        r = await client.post(url, json={"channel_id": "x", "agent": reserved})
        assert r.status_code == 422 and r.json()["detail"][0]["type"] == "name_rule"
    assert "x" not in (await _state(client, world.c1))["channels"]


# ── Agent page: PUT /agents/{name}/connectors ───────────────────────────


async def test_switch_on_free_rows_and_switch_off_own_rows(client, world) -> None:
    body = {
        world.c1: {
            "peers": {"p-free": True, "p-alpha": False},
            "channels": {
                "ch-free": {"on": True, "always_listen": False},
                "ch-alpha": {"on": False},
            },
        }
    }
    r = await client.put("/api/agents/alpha/connectors", json=body)
    assert r.status_code == 200, r.text
    assert r.json()["skipped"] == []
    state = await _state(client, world.c1)
    assert state["peers"]["p-free"] == "alpha" and state["peers"]["p-alpha"] is None
    assert state["channels"]["ch-free"] == ("alpha", False)  # always_listen from the request
    assert state["channels"]["ch-alpha"][0] is None
    # the response is the updated connectors list
    by_id = {c["id"]: c for c in r.json()["connectors"]}
    assert set(by_id) == {world.c1, world.c2}
    assert {p["peer_id"]: p["agent"] for p in by_id[world.c1]["peers"]}["p-free"] == "alpha"


async def test_entries_left_out_are_unchanged(client, world) -> None:
    before = await _state(client, world.c1)
    r = await client.put(
        "/api/agents/alpha/connectors", json={world.c1: {"peers": {"p-free": True}}}
    )
    assert r.status_code == 200
    after = await _state(client, world.c1)
    assert {k: v for k, v in after["peers"].items() if k != "p-free"} == {
        k: v for k, v in before["peers"].items() if k != "p-free"
    }
    assert after["channels"] == before["channels"]


async def test_always_listen_of_an_own_row_can_change(client, world) -> None:
    r = await client.put(
        "/api/agents/alpha/connectors",
        json={world.c1: {"channels": {"ch-alpha": {"on": True, "always_listen": True}}}},
    )
    assert r.status_code == 200
    assert (await _state(client, world.c1))["channels"]["ch-alpha"] == ("alpha", True)


async def test_switching_on_a_row_owned_by_another_agent_is_a_409(client, world) -> None:
    for body in (
        {world.c1: {"peers": {"p-beta": True}}},
        {world.c1: {"channels": {"ch-beta": {"on": True}}}},
    ):
        r = await client.put("/api/agents/alpha/connectors", json=body)
        assert r.status_code == 409, r.text
        loc = r.json()["detail"][0]["loc"]
        assert loc[:2] == ["body", world.c1] and loc[-1] in ("p-beta", "ch-beta")
    state = await _state(client, world.c1)
    assert state["peers"]["p-beta"] == "beta" and state["channels"]["ch-beta"][0] == "beta"


async def test_take_over_with_the_expected_owner_moves_the_row(client, world) -> None:
    body = {
        world.c1: {
            "peers": {"p-beta": True},
            "channels": {"ch-beta": {"on": True, "always_listen": False}},
            "take_over": {"peers": {"p-beta": "beta"}, "channels": {"ch-beta": "beta"}},
        }
    }
    r = await client.put("/api/agents/alpha/connectors", json=body)
    assert r.status_code == 200, r.text
    state = await _state(client, world.c1)
    assert state["peers"]["p-beta"] == "alpha"
    assert state["channels"]["ch-beta"] == ("alpha", False)  # reset from the request, not kept


async def test_take_over_resets_always_listen_to_the_requests_default(client, world) -> None:
    """DD2: a move sets ``always_listen`` from the request (default checked)."""
    await world.entries.add_channel(world.c1, "quiet", "beta", always_listen=False)
    r = await client.put(
        "/api/agents/alpha/connectors",
        json={world.c1: {"take_over": {"channels": {"quiet": "beta"}}}},
    )
    assert r.status_code == 200
    assert (await _state(client, world.c1))["channels"]["quiet"] == ("alpha", True)


async def test_take_over_from_a_different_owner_than_expected_is_a_409_and_writes_nothing(
    client, world
) -> None:
    body = {
        world.c1: {
            "peers": {"p-free": True},
            "take_over": {"channels": {"ch-beta": "gamma"}},  # the real owner is beta
        }
    }
    before = await _state(client, world.c1)
    r = await client.put("/api/agents/alpha/connectors", json=body)
    assert r.status_code == 409, r.text
    assert r.json()["detail"][0]["loc"] == ["body", world.c1, "channels", "ch-beta"]
    assert await _state(client, world.c1) == before  # the free peer was not switched on either


async def test_switch_off_never_clears_another_agents_row(client, world) -> None:
    r = await client.put(
        "/api/agents/alpha/connectors",
        json={
            world.c1: {
                "peers": {"p-beta": False, "p-free": False},
                "channels": {"ch-beta": {"on": False}, "never-seen": {"on": False}},
            }
        },
    )
    assert r.status_code == 200, r.text
    state = await _state(client, world.c1)
    assert state["peers"]["p-beta"] == "beta" and state["channels"]["ch-beta"][0] == "beta"
    skipped = r.json()["skipped"]
    assert {(s["kind"], s["id"]) for s in skipped} == {
        ("peer", "p-beta"),
        ("peer", "p-free"),
        ("channel", "ch-beta"),
        ("channel", "never-seen"),
    }
    assert all(s["connector_id"] == world.c1 for s in skipped)


async def test_an_unknown_peer_is_a_422_and_an_unknown_channel_is_created(client, world) -> None:
    r = await client.put(
        "/api/agents/alpha/connectors", json={world.c1: {"peers": {"nobody": True}}}
    )
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"] == ["body", world.c1, "peers", "nobody"]
    r = await client.put(
        "/api/agents/alpha/connectors",
        json={world.c1: {"channels": {"typed-in": {"on": True}}}},
    )
    assert r.status_code == 200
    assert (await _state(client, world.c1))["channels"]["typed-in"] == ("alpha", True)


async def test_the_path_name_is_a_404_when_unknown_and_the_name_rule_when_reserved(
    client, world
) -> None:
    assert (await client.put("/api/agents/nobody/connectors", json={})).status_code == 404
    for reserved in ("default", "GleepGlorp"):
        r = await client.put(f"/api/agents/{reserved}/connectors", json={})
        assert r.status_code == 422 and r.json()["detail"][0]["type"] == "name_rule"


async def test_an_unknown_connector_is_a_404_naming_it_and_writes_nothing(client, world) -> None:
    before = await _state(client, world.c1)
    r = await client.put(
        "/api/agents/alpha/connectors",
        json={world.c1: {"peers": {"p-free": True}}, "no-such-connector": {"peers": {}}},
    )
    assert r.status_code == 404
    assert r.json()["detail"][0]["loc"] == ["body", "no-such-connector"]
    assert await _state(client, world.c1) == before


async def test_all_or_nothing_across_connectors(client, world) -> None:
    """A refusal on the second connector leaves the first untouched."""
    before = (await _state(client, world.c1), await _state(client, world.c2))
    r = await client.put(
        "/api/agents/alpha/connectors",
        json={
            world.c1: {"peers": {"p-free": True}, "channels": {"ch-free": {"on": True}}},
            world.c2: {"peers": {"nobody": True}},
        },
    )
    assert r.status_code == 422
    assert (await _state(client, world.c1), await _state(client, world.c2)) == before


async def test_body_shape_errors_are_422s_with_a_loc(client, world) -> None:
    for body, loc in (
        ({world.c1: []}, ["body", world.c1]),
        ({world.c1: {"peers": {"p-free": "yes"}}}, ["body", world.c1, "peers", "p-free"]),
        ({world.c1: {"channels": {"x": True}}}, ["body", world.c1, "channels", "x"]),
        ({world.c1: {"take_over": {"peers": {"p": 5}}}}, ["body", world.c1, "take_over", "peers"]),
    ):
        r = await client.put("/api/agents/alpha/connectors", json=body)
        assert r.status_code == 422, (body, r.text)
        assert r.json()["detail"][0]["loc"] == loc


async def test_each_write_is_one_transaction_and_the_agent_lock_is_held(
    client, world, monkeypatch
) -> None:
    """DD11: the route holds ``agent_write_lock(name)`` and runs the write in ONE
    ``write_transaction`` (a second one inside would raise: the guard is not re-entrant)."""
    from the_one.interfaces.web import connectors_api

    held: list[bool] = []
    real_lock = connectors_api.agent_write_lock

    class _Spy:
        def __init__(self, name):
            self._cm = real_lock(name)

        async def __aenter__(self):
            held.append(True)
            return await self._cm.__aenter__()

        async def __aexit__(self, *exc):
            held.append(False)
            return await self._cm.__aexit__(*exc)

    monkeypatch.setattr(connectors_api, "agent_write_lock", _Spy)
    r = await client.put(
        "/api/agents/alpha/connectors", json={world.c1: {"peers": {"p-free": True}}}
    )
    assert r.status_code == 200
    assert held == [True, False]
    await asyncio.sleep(0)
