"""Sortie 23 leg 2: channel options by name (DD13), the pasted-id handling of the two routes that
create channels (DD11/DD12), and the fake-platforms end to end.

``GET /connectors/{id}/channel-options`` and its degradation contract; ``POST
/connectors/{id}/channels`` and ``PUT /agents/{name}/connectors`` with a pasted thread (stored as
its parent), a pasted DM (refused) and no network call ever made inside a lock.
"""

from __future__ import annotations

import asyncio
import logging

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from tests._api_app import shared_app
from tests._credential_helpers import auth_headers
from tests._fake_platforms_world import (
    Running,
    discord_client,
    fake_platforms,
    start_fake,
    telegram_client,
)
from the_one.connectors import channel_lookup
from the_one.connectors.base import ChannelOption
from the_one.connectors.discord._rest import DiscordRestError, DiscordTransportError, RestClient
from the_one.connectors.manager import ConnectorManager, _ListenerEntry, set_manager
from the_one.db.connection import get_connection
from the_one.db.repositories import ConnectorDirectoryRepository

pytestmark = pytest.mark.usefixtures("isolated_db")


# ── apparatus ─────────────────────────────────────────────────────────────


class FakeClient:
    """A live client with the optional hooks. Every ``describe_channel`` records whether a lock
    was held (a violation is read by the test after the request: the route swallows a raise)."""

    def __init__(self, listing=None, describes=None, *, list_error=None, delay=0.0, agent=None):
        self.listing = listing if listing is not None else []
        self.describes = describes or {}
        self.list_error = list_error
        self.delay = delay
        self.agent = agent
        self.calls: list[str] = []
        self.violations: list[str] = []
        self.in_flight = 0
        self.peak = 0

    def _check_no_lock(self, what: str) -> None:
        from the_one.agent import service
        from the_one.db import _write_lock

        if _write_lock._lock.locked() or _write_lock._owner is not None:
            self.violations.append(f"{what}: write lock held")
        if self.agent is not None and self.agent in service._agent_locks:
            self.violations.append(f"{what}: agent lock held")

    async def list_channels(self):
        self._check_no_lock("list_channels")
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.list_error is not None:
            raise self.list_error
        return self.listing

    async def describe_channel(self, channel_id):
        self.calls.append(channel_id)
        self._check_no_lock(f"describe_channel({channel_id})")
        self.in_flight += 1
        self.peak = max(self.peak, self.in_flight)
        try:
            if self.delay:
                await asyncio.sleep(self.delay)
            result = self.describes.get(channel_id)
            if isinstance(result, Exception):
                raise result
            return result
        finally:
            self.in_flight -= 1


class DescribeOnly:
    """A live client with ``describe_channel`` but no ``list_channels`` (Telegram's shape)."""

    async def describe_channel(self, channel_id):
        return None


@pytest.fixture
async def client():
    async with AsyncClient(
        transport=ASGITransport(app=shared_app()), base_url="http://test", headers=auth_headers()
    ) as c:
        yield c


@pytest.fixture
def manager():
    m = ConnectorManager()
    set_manager(m)
    yield m
    set_manager(None)


def _install(manager: ConnectorManager, connector_id: str, live) -> None:
    manager._listeners[connector_id] = _ListenerEntry(task=None, client=live)  # type: ignore[arg-type]


@pytest.fixture
async def world(client: AsyncClient, manager, monkeypatch):
    from the_one.config import settings

    monkeypatch.setattr(settings, "dev_mode", True)
    monkeypatch.setenv("THE_ONE_STUB_TEST_ENDPOINT", "1")
    r = await client.post(
        "/api/connectors",
        json={"name": "C1", "type": "stub", "config": {"enabled": False}, "secrets": {}},
    )
    assert r.status_code == 201, r.text
    for agent in ("alpha", "beta"):
        assert (await client.post("/api/agents", json={"name": agent})).status_code == 201
    return type("W", (), {"cid": r.json()["id"], "manager": manager})


async def _channels(client: AsyncClient, cid: str) -> dict[str, dict]:
    got = (await client.get(f"/api/connectors/{cid}")).json()
    return {c["channel_id"]: c for c in got["channels"]}


def _opt(channel_id, name, group=None, kind="channel", parent_id=None) -> ChannelOption:
    return ChannelOption(channel_id, name, group, kind, parent_id)


async def _seed_directory(cid: str, kind: str, platform_id: str, name: str, **kw) -> None:
    await ConnectorDirectoryRepository(await get_connection()).upsert(
        connector_id=cid,
        kind=kind,
        platform_id=platform_id,
        thread_id=kw.get("thread_id"),
        display_name=name,
        username=kw.get("username"),
        group_name=kw.get("group_name"),
        parent_id=kw.get("parent_id"),
    )


# ── AC4: the route ────────────────────────────────────────────────────────


async def test_platform_source_lists_every_channel_with_its_owner(client, world) -> None:
    live = FakeClient(listing=[_opt("c1", "general", "Alpha"), _opt("c2", "news", "Alpha")])
    _install(world.manager, world.cid, live)
    assert (
        await client.post(
            f"/api/connectors/{world.cid}/channels", json={"channel_id": "c2", "agent": "alpha"}
        )
    ).status_code == 201
    r = await client.get(f"/api/connectors/{world.cid}/channel-options")
    assert r.status_code == 200
    assert r.json() == {
        "options": [
            {"channel_id": "c1", "name": "general", "group": "Alpha", "agent": None},
            {"channel_id": "c2", "name": "news", "group": "Alpha", "agent": "alpha"},
        ],
        "source": "platform",
    }


async def test_a_bot_in_no_guilds_is_platform_with_no_options(client, world) -> None:
    _install(world.manager, world.cid, FakeClient(listing=[]))
    r = await client.get(f"/api/connectors/{world.cid}/channel-options")
    assert r.json() == {"options": [], "source": "platform"}


async def test_observed_source_has_channels_only_no_threads_no_peers(client, world) -> None:
    cid = world.cid
    await _seed_directory(cid, "channel", "ch-a", "alpha-room", group_name="G")
    await _seed_directory(cid, "channel", "ch-b", "beta-room")
    await _seed_directory(cid, "channel", "th-1", "a thread", thread_id="th-1", parent_id="ch-a")
    await _seed_directory(cid, "peer", "p-1", "Ann")
    await ConnectorDirectoryRepository(await get_connection()).upsert(
        connector_id="other",
        kind="channel",
        platform_id="x",
        thread_id=None,
        display_name="other connector",
        username=None,
    )
    await client.post(
        f"/api/connectors/{cid}/channels", json={"channel_id": "ch-b", "agent": "beta"}
    )
    for live in (None, DescribeOnly()):
        if live is not None:
            _install(world.manager, cid, live)
        r = await client.get(f"/api/connectors/{cid}/channel-options")
        assert r.status_code == 200
        assert r.json() == {
            "options": [
                {"channel_id": "ch-a", "name": "alpha-room", "group": "G", "agent": None},
                {"channel_id": "ch-b", "name": "beta-room", "group": None, "agent": "beta"},
            ],
            "source": "observed",
        }


async def test_unknown_connector_is_404(client, world) -> None:
    assert (await client.get("/api/connectors/nope/channel-options")).status_code == 404


# ── AC5: degradation ──────────────────────────────────────────────────────

_FAILURES = [
    DiscordRestError("GET /users/@me/guilds -> 401", status=401),
    DiscordRestError("GET /users/@me/guilds -> 403", status=403),
    DiscordRestError("rate limited", status=429),
    DiscordTransportError("GET /users/@me/guilds failed: ConnectError"),
    RuntimeError("anything at all"),
]


@pytest.mark.parametrize(
    "failure", _FAILURES, ids=["rest-401", "rest-403", "rest-429", "transport", "generic"]
)
async def test_a_failing_list_falls_back_to_observed_and_warns_once(
    client, world, caplog, failure
) -> None:
    await _seed_directory(world.cid, "channel", "ch-a", "alpha-room")
    _install(world.manager, world.cid, FakeClient(list_error=failure))
    with caplog.at_level(logging.WARNING, logger="the_one.connectors.channel_lookup"):
        r = await client.get(f"/api/connectors/{world.cid}/channel-options")
    assert r.status_code == 200 and r.json()["source"] == "observed"
    assert [o["channel_id"] for o in r.json()["options"]] == ["ch-a"]
    warnings = [x for x in caplog.records if x.name == "the_one.connectors.channel_lookup"]
    assert len(warnings) == 1 and world.cid in warnings[0].getMessage()
    assert str(failure) not in warnings[0].getMessage()  # the id only, never the platform's text


async def test_a_slow_list_times_out_into_observed(client, world, caplog, monkeypatch) -> None:
    monkeypatch.setattr(channel_lookup, "CHANNEL_LOOKUP_TIMEOUT_SECONDS", 0.05)
    await _seed_directory(world.cid, "channel", "ch-a", "alpha-room")
    _install(world.manager, world.cid, FakeClient(listing=[_opt("c1", "x")], delay=30))
    with caplog.at_level(logging.WARNING, logger="the_one.connectors.channel_lookup"):
        r = await asyncio.wait_for(client.get(f"/api/connectors/{world.cid}/channel-options"), 5)
    assert r.status_code == 200 and r.json()["source"] == "observed"
    assert len([x for x in caplog.records if x.name.endswith("channel_lookup")]) == 1


async def test_a_cancelled_request_leaves_no_rate_limiter_lock_held() -> None:
    """A ``wait_for`` that cancels a request mid-flight must not strand the route's rate-limit
    lock: the next call to the same route proceeds."""
    gate = asyncio.Event()
    seen = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal seen
        seen += 1
        if seen == 1:
            await gate.wait()  # never set: the first call hangs until cancelled
        return httpx.Response(200, json=[])

    rest = RestClient(
        "tok", base_url="https://discord.test/api/v10", transport=httpx.MockTransport(handler)
    )
    try:
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(rest.list_guilds(), 0.05)
        assert await asyncio.wait_for(rest.list_guilds(), 2) == []
    finally:
        await rest.aclose()


# ── AC6: POST /connectors/{id}/channels with a pasted id ──────────────────

_THREAD = _opt("th-1", "release-planning", "Alpha", "thread", "parent-1")
_PARENT = _opt("parent-1", "general", "Alpha")


async def test_post_a_pasted_channel_stores_the_looked_up_name(client, world) -> None:
    live = FakeClient(describes={"c-9": _opt("c-9", "random", "Beta")})
    _install(world.manager, world.cid, live)
    r = await client.post(f"/api/connectors/{world.cid}/channels", json={"channel_id": "c-9"})
    assert r.status_code == 201
    assert (r.json()["channel_id"], r.json()["name"], r.json()["group"]) == (
        "c-9",
        "random",
        "Beta",
    )
    assert live.calls == ["c-9"] and live.violations == []


async def test_post_a_pasted_thread_is_stored_as_its_parent_with_the_parents_name(
    client, world
) -> None:
    live = FakeClient(describes={"th-1": _THREAD, "parent-1": _PARENT})
    _install(world.manager, world.cid, live)
    r = await client.post(
        f"/api/connectors/{world.cid}/channels", json={"channel_id": "th-1", "agent": "alpha"}
    )
    assert r.status_code == 201
    assert (r.json()["channel_id"], r.json()["name"], r.json()["agent"]) == (
        "parent-1",
        "general",
        "alpha",
    )
    assert live.calls == ["th-1", "parent-1"] and live.violations == []
    rows = await _channels(client, world.cid)
    assert list(rows) == ["parent-1"]  # no row of the thread's own
    assert rows["parent-1"]["name"] == "general"  # never the thread's name


async def test_post_a_pasted_thread_whose_parent_lookup_fails_stores_the_parent_unnamed(
    client, world
) -> None:
    live = FakeClient(describes={"th-1": _THREAD, "parent-1": RuntimeError("boom")})
    _install(world.manager, world.cid, live)
    r = await client.post(f"/api/connectors/{world.cid}/channels", json={"channel_id": "th-1"})
    assert r.status_code == 201
    assert r.json()["channel_id"] == "parent-1" and r.json()["name"] is None


async def test_post_a_thread_with_no_parent_is_stored_as_given(client, world) -> None:
    orphan = _opt("th-2", "orphan", "Alpha", "thread", None)
    _install(world.manager, world.cid, FakeClient(describes={"th-2": orphan}))
    r = await client.post(f"/api/connectors/{world.cid}/channels", json={"channel_id": "th-2"})
    assert r.status_code == 201 and r.json()["channel_id"] == "th-2"


async def test_post_a_pasted_direct_message_is_refused_and_writes_nothing(client, world) -> None:
    live = FakeClient(describes={"dm-1": _opt("dm-1", None, None, "dm")})
    _install(world.manager, world.cid, live)
    r = await client.post(f"/api/connectors/{world.cid}/channels", json={"channel_id": "dm-1"})
    assert r.status_code == 422
    assert r.json()["detail"] == [
        {
            "type": "value_error",
            "loc": ["channel_id"],
            "msg": "That's a direct message, not a channel",
        }
    ]
    assert await _channels(client, world.cid) == {}


@pytest.mark.parametrize("how", ["error", "none", "no_client", "timeout"])
async def test_post_stores_the_id_as_given_when_the_lookup_cannot_answer(
    client, world, monkeypatch, how
) -> None:
    if how == "error":
        _install(world.manager, world.cid, FakeClient(describes={"c-1": RuntimeError("x")}))
    elif how == "none":
        _install(world.manager, world.cid, FakeClient())
    elif how == "timeout":
        monkeypatch.setattr(channel_lookup, "CHANNEL_LOOKUP_TIMEOUT_SECONDS", 0.05)
        _install(world.manager, world.cid, FakeClient(delay=30))
    r = await client.post(f"/api/connectors/{world.cid}/channels", json={"channel_id": "c-1"})
    assert r.status_code == 201
    assert r.json()["channel_id"] == "c-1" and r.json()["name"] is None


async def test_post_a_thread_whose_parent_already_has_a_row_is_a_409(client, world) -> None:
    _install(world.manager, world.cid, FakeClient(describes={"th-1": _THREAD, "parent-1": _PARENT}))
    assert (
        await client.post(f"/api/connectors/{world.cid}/channels", json={"channel_id": "parent-1"})
    ).status_code == 201
    r = await client.post(f"/api/connectors/{world.cid}/channels", json={"channel_id": "th-1"})
    assert r.status_code == 409


# ── AC6: PUT /agents/{name}/connectors with unknown channels ──────────────


def _put(client, name, body):
    return client.put(f"/api/agents/{name}/connectors", json=body)


async def test_put_an_unknown_agent_is_a_404_before_any_network_io(client, world) -> None:
    live = FakeClient(describes={"c-1": _opt("c-1", "x")})
    _install(world.manager, world.cid, live)
    r = await _put(client, "nobody", {world.cid: {"channels": {"c-1": {"on": True}}}})
    assert r.status_code == 404 and live.calls == []


async def test_put_describes_each_unknown_on_channel_once_and_never_known_or_off_ones(
    client, world
) -> None:
    cid = world.cid
    live = FakeClient(
        describes={"new-1": _opt("new-1", "random", "Beta"), "new-2": _opt("new-2", "dev-chat")},
        agent="alpha",
    )
    _install(world.manager, cid, live)
    await client.post(f"/api/connectors/{cid}/channels", json={"channel_id": "known"})
    live.calls.clear()
    r = await _put(
        client,
        "alpha",
        {
            cid: {
                "channels": {
                    "known": {"on": True},
                    "new-1": {"on": True},
                    "new-2": {"on": True, "always_listen": False},
                    "never": {"on": False},
                }
            }
        },
    )
    assert r.status_code == 200, r.text
    assert sorted(live.calls) == ["new-1", "new-2"]  # once each; not known, not off
    assert live.violations == []
    rows = await _channels(client, cid)
    assert (rows["new-1"]["name"], rows["new-1"]["group"], rows["new-1"]["agent"]) == (
        "random",
        "Beta",
        "alpha",
    )
    assert rows["new-2"]["name"] == "dev-chat" and rows["new-2"]["always_listen"] is False
    assert rows["known"]["agent"] == "alpha" and "never" not in rows


async def test_put_a_pasted_thread_is_switched_on_as_its_parent(client, world) -> None:
    cid = world.cid
    live = FakeClient(describes={"th-1": _THREAD, "parent-1": _PARENT}, agent="alpha")
    _install(world.manager, cid, live)
    r = await _put(client, "alpha", {cid: {"channels": {"th-1": {"on": True}}}})
    assert r.status_code == 200, r.text
    assert live.calls.count("th-1") == 1 and live.calls.count("parent-1") == 1
    assert live.violations == []
    rows = await _channels(client, cid)
    assert list(rows) == ["parent-1"]
    assert (rows["parent-1"]["name"], rows["parent-1"]["agent"]) == ("general", "alpha")


async def test_put_a_thread_merges_with_the_parents_entry_in_the_same_body(client, world) -> None:
    cid = world.cid
    _install(world.manager, cid, FakeClient(describes={"th-1": _THREAD, "parent-1": _PARENT}))
    r = await _put(
        client,
        "alpha",
        {
            cid: {
                "channels": {
                    "th-1": {"on": True},
                    "parent-1": {"on": False, "always_listen": False},
                }
            }
        },
    )
    assert r.status_code == 200, r.text
    rows = await _channels(client, cid)
    assert list(rows) == ["parent-1"]
    assert rows["parent-1"]["agent"] == "alpha" and rows["parent-1"]["always_listen"] is False


async def test_put_take_over_and_errors_name_the_parent_after_a_thread_rewrite(
    client, world
) -> None:
    cid = world.cid
    _install(world.manager, cid, FakeClient(describes={"th-1": _THREAD, "parent-1": _PARENT}))
    # a parent row owned by beta is not yet known to the pre-pass for th-1 (th-1 has no row)
    await client.post(
        f"/api/connectors/{cid}/channels", json={"channel_id": "parent-1", "agent": "beta"}
    )
    plain = await _put(client, "alpha", {cid: {"channels": {"th-1": {"on": True}}}})
    assert plain.status_code == 409
    assert plain.json()["detail"][0]["loc"] == ["body", cid, "channels", "parent-1"]
    taken = await _put(
        client,
        "alpha",
        {
            cid: {
                "channels": {"th-1": {"on": True}},
                "take_over": {"channels": {"th-1": "beta"}},
            }
        },
    )
    assert taken.status_code == 200, taken.text
    assert (await _channels(client, cid))["parent-1"]["agent"] == "alpha"


async def test_put_a_pasted_direct_message_refuses_the_whole_save(client, world) -> None:
    cid = world.cid
    live = FakeClient(
        describes={"dm-1": _opt("dm-1", None, None, "dm"), "fine": _opt("fine", "ok")}
    )
    _install(world.manager, cid, live)
    r = await _put(
        client, "alpha", {cid: {"channels": {"fine": {"on": True}, "dm-1": {"on": True}}}}
    )
    assert r.status_code == 422
    assert r.json()["detail"] == [
        {
            "type": "value_error",
            "loc": ["body", cid, "channels", "dm-1"],
            "msg": "That's a direct message, not a channel",
        }
    ]
    assert await _channels(client, cid) == {}  # all-or-nothing: "fine" was not written either


async def test_put_describes_in_parallel_up_to_the_cap(client, world) -> None:
    cid = world.cid
    ids = [f"n-{i}" for i in range(9)]
    live = FakeClient(describes={i: _opt(i, i) for i in ids}, delay=0.03)
    _install(world.manager, cid, live)
    r = await _put(client, "alpha", {cid: {"channels": {i: {"on": True} for i in ids}}})
    assert r.status_code == 200
    assert 1 < live.peak <= channel_lookup.DESCRIBE_CONCURRENCY == 4
    assert sorted(live.calls) == sorted(ids)
    assert len(await _channels(client, cid)) == 9


async def test_put_with_a_slow_platform_still_saves_the_ids_as_given(
    client, world, monkeypatch
) -> None:
    monkeypatch.setattr(channel_lookup, "CHANNEL_LOOKUP_TIMEOUT_SECONDS", 0.05)
    cid = world.cid
    _install(world.manager, cid, FakeClient(delay=30))
    r = await asyncio.wait_for(_put(client, "alpha", {cid: {"channels": {"c-1": {"on": True}}}}), 5)
    assert r.status_code == 200
    row = (await _channels(client, cid))["c-1"]
    assert row["agent"] == "alpha" and row["name"] is None


# ── AC8: end to end on the fake platforms ─────────────────────────────────


@pytest.fixture
async def fake():
    running, server, task = await start_fake()
    try:
        yield running
    finally:
        await running.http.aclose()
        server.should_exit = True
        await asyncio.wait_for(task, 10)


async def test_discord_listing_to_options_to_add_by_name(
    client: AsyncClient, world, fake: Running, tmp_path
) -> None:
    cid = world.cid
    async with discord_client(fake, tmp_path, cid) as (live, _inbound):
        _install(world.manager, cid, live)
        options = (await client.get(f"/api/connectors/{cid}/channel-options")).json()
        assert options["source"] == "platform"
        by_name = {o["name"]: o for o in options["options"]}
        assert sorted(by_name) == ["announcements", "dev-chat", "general", "random"]
        general = by_name["general"]
        assert general["group"] == "Fake Guild Alpha" and general["agent"] is None
        r = await client.post(
            f"/api/connectors/{cid}/channels", json={"channel_id": general["channel_id"]}
        )
        assert r.status_code == 201
        assert (r.json()["name"], r.json()["group"]) == ("general", "Fake Guild Alpha")
        # the listing is now annotated with the new row's owner state
        again = (await client.get(f"/api/connectors/{cid}/channel-options")).json()
        assert {o["channel_id"] for o in again["options"]} >= {general["channel_id"]}
        # a pasted thread of the same channel is that channel (already added: a 409)
        dup = await client.post(
            f"/api/connectors/{cid}/channels",
            json={"channel_id": fake_platforms.THREAD_PLANNING},
        )
        assert dup.status_code == 409


async def test_discord_pasted_thread_through_the_agent_save_lands_on_its_parent(
    client: AsyncClient, world, fake: Running, tmp_path
) -> None:
    cid = world.cid
    async with discord_client(fake, tmp_path, cid) as (live, _inbound):
        _install(world.manager, cid, live)
        r = await _put(
            client, "alpha", {cid: {"channels": {fake_platforms.THREAD_PLANNING: {"on": True}}}}
        )
        assert r.status_code == 200, r.text
    rows = await _channels(client, cid)
    assert list(rows) == [fake_platforms.CHANNEL_GENERAL]
    assert rows[fake_platforms.CHANNEL_GENERAL]["name"] == "general"
    assert rows[fake_platforms.CHANNEL_GENERAL]["agent"] == "alpha"


async def test_telegram_pasted_group_id_is_stored_with_its_title(
    client: AsyncClient, world, fake: Running, tmp_path
) -> None:
    cid = world.cid
    async with telegram_client(fake, tmp_path, cid) as (live, _inbound):
        _install(world.manager, cid, live)
        assert getattr(live, "list_channels", None) is None
        r = await client.post(
            f"/api/connectors/{cid}/channels",
            json={"channel_id": fake_platforms.TELEGRAM_SUPERGROUP},
        )
        assert r.status_code == 201, r.text
        assert r.json()["channel_id"] == "-1001000000001"  # passed through unchanged
        assert r.json()["name"] == "Fake Supergroup"
        dm = await client.post(f"/api/connectors/{cid}/channels", json={"channel_id": "42"})
        assert dm.status_code == 422
        options = (await client.get(f"/api/connectors/{cid}/channel-options")).json()
    assert options["source"] == "observed"
    assert [o["name"] for o in options["options"]] == ["Fake Supergroup"]
