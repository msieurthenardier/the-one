"""Sortie 24 leg 2 (DD6): ``POST /connectors/{id}/peers`` (add a bot by id), the user lookup in
``channel_lookup`` and ``ConnectorEntryRepository.add_bot``. Tokens here are fake."""

from __future__ import annotations

import asyncio
import logging

import pytest
from httpx import ASGITransport, AsyncClient

from tests._api_app import shared_app
from tests._credential_helpers import auth_headers
from tests._fake_platforms_world import Running, discord_client, fake_platforms, start_fake
from the_one.connectors import channel_lookup
from the_one.connectors.base import PeerOption
from the_one.connectors.manager import ConnectorManager, _ListenerEntry, set_manager
from the_one.db.connection import get_connection
from the_one.db.connector_entries import ConnectorEntryRepository

pytestmark = pytest.mark.usefixtures("isolated_db")

SENTINEL = "SENTINEL-platform-body-xyz"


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


class _Live:
    """A live client with the optional user hooks."""

    def __init__(self, answer=None, *, own=None, error=None, delay=0.0):
        self.answer = answer
        self.own_user_id = own
        self.error = error
        self.delay = delay
        self.calls: list[str] = []

    async def describe_user(self, user_id):
        self.calls.append(user_id)
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error is not None:
            raise self.error
        return self.answer


async def _connector(client: AsyncClient, ctype: str, secrets: dict | None = None) -> str:
    r = await client.post(
        "/api/connectors",
        json={
            "name": f"C-{ctype}",
            "type": ctype,
            "config": {"enabled": False},
            "secrets": secrets if secrets is not None else {"token": "123456:FAKE-TOKEN"},
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.fixture
async def world(client: AsyncClient, monkeypatch):
    from the_one.config import settings

    monkeypatch.setattr(settings, "dev_mode", True)
    monkeypatch.setenv("THE_ONE_STUB_TEST_ENDPOINT", "1")
    for agent in ("alpha", "beta"):
        assert (await client.post("/api/agents", json={"name": agent})).status_code == 201
    return type(
        "W",
        (),
        {
            "stub": await _connector(client, "stub", {}),
            "discord": await _connector(client, "discord", {"token": "dtok"}),
            "telegram": await _connector(client, "telegram"),
        },
    )


async def _add(client, cid, body):
    return await client.post(f"/api/connectors/{cid}/peers", json=body)


async def _repo() -> ConnectorEntryRepository:
    return ConnectorEntryRepository(await get_connection())


def _msg(r) -> str:
    return r.json()["detail"][0]["msg"]


# ── validation ────────────────────────────────────────────────────────────


async def test_unknown_connector_is_404(client, world) -> None:
    assert (await _add(client, "nope", {"peer_id": "1"})).status_code == 404


@pytest.mark.parametrize("bad", [None, 123, "", "  ", "abc", "12a", "-5", "1" * 21, "٣٤", "1.5"])
async def test_a_bad_peer_id_is_a_422_on_peer_id(client, world, bad) -> None:
    r = await _add(client, world.stub, {"peer_id": bad})
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"] == ["peer_id"]
    assert _msg(r) == "Enter the bot's numeric id."


async def test_agent_is_checked(client, world) -> None:
    r = await _add(client, world.stub, {"peer_id": "5", "agent": "ghost"})
    assert r.status_code == 422 and r.json()["detail"][0]["loc"] == ["agent"]
    r = await _add(client, world.stub, {"peer_id": "5", "agent": "GleepGlorp"})
    assert r.status_code == 422 and r.json()["detail"][0]["type"] == "name_rule"


async def test_adds_a_bot_trimmed_and_canonicalized(client, world) -> None:
    r = await _add(client, world.stub, {"peer_id": "  0012345 ", "agent": "alpha"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["peer_id"] == "12345" and body["agent"] == "alpha" and body["is_bot"] is True
    got = (await client.get(f"/api/connectors/{world.stub}")).json()
    assert [p["peer_id"] for p in got["peers"]] == ["12345"]
    assert (await _add(client, world.stub, {"peer_id": "7"})).json()["agent"] is None


# ── already listed ────────────────────────────────────────────────────────


async def test_an_already_paired_person_is_a_409_not_a_person_refusal(
    client, world, manager, monkeypatch
) -> None:
    repo = await _repo()
    await repo.pair_peer(world.discord, "42", "alpha", name="Alice", username="alice")
    live = _Live(PeerOption("Alice", "alice", False))
    _install(manager, world.discord, live)
    r = await _add(client, world.discord, {"peer_id": "42"})
    assert r.status_code == 409
    assert r.json()["detail"] == "Alice is already on this list."
    assert live.calls == []  # decided before any lookup


async def test_409_names_username_then_id(client, world) -> None:
    repo = await _repo()
    await repo.add_bot(world.stub, "1", None, username="botty")
    await repo.add_bot(world.stub, "2", None)
    assert (await _add(client, world.stub, {"peer_id": "1"})).status_code == 409
    r = await _add(client, world.stub, {"peer_id": "2"})
    assert r.json()["detail"] == "2 is already on this list."


async def test_a_race_in_add_bot_is_the_same_409(client, world, monkeypatch) -> None:
    real = ConnectorEntryRepository.add_bot

    async def racing(self, connector_id, peer_id, *a, **kw):
        await real(self, connector_id, peer_id, None)  # someone else wins first
        return await real(self, connector_id, peer_id, *a, **kw)

    monkeypatch.setattr(ConnectorEntryRepository, "add_bot", racing)
    r = await _add(client, world.stub, {"peer_id": "9"})
    assert r.status_code == 409 and r.json()["detail"] == "9 is already on this list."


# ── own bot ───────────────────────────────────────────────────────────────


async def test_telegram_own_bot_is_refused_with_no_live_client(client, world) -> None:
    # No live client is installed: only the token-prefix check can catch this.
    r = await _add(client, world.telegram, {"peer_id": "0123456"})
    assert r.status_code == 422 and _msg(r) == "That's this connector's own bot."
    assert (await _add(client, world.telegram, {"peer_id": "654321"})).status_code == 201


async def test_a_malformed_telegram_token_skips_the_check(client, world) -> None:
    cid = await _connector(client, "telegram", {"token": "no-colon-here"})
    assert (await _add(client, cid, {"peer_id": "123456"})).status_code == 201


async def test_discord_own_bot_uses_the_live_client(client, world, manager) -> None:
    assert (await _add(client, world.discord, {"peer_id": "900"})).status_code == 201  # no client
    _install(manager, world.discord, _Live(own="901"))
    r = await _add(client, world.discord, {"peer_id": "901"})
    assert r.status_code == 422 and _msg(r) == "That's this connector's own bot."


# ── outcomes ──────────────────────────────────────────────────────────────


async def test_a_person_is_refused(client, world, manager) -> None:
    _install(manager, world.discord, _Live(PeerOption("Pat", "pat", False)))
    r = await _add(client, world.discord, {"peer_id": "77"})
    assert r.status_code == 422 and r.json()["detail"][0]["loc"] == ["peer_id"]
    assert _msg(r) == "That id belongs to a person, not a bot. People pair with a code."
    assert await (await _repo()).peer(world.discord, "77") is None


async def test_a_missing_user_is_refused(client, world, manager) -> None:
    _install(manager, world.discord, _Live(None))
    r = await _add(client, world.discord, {"peer_id": "78"})
    assert r.status_code == 422
    assert _msg(r) == "No Discord user has that id. Check it and try again."


async def test_a_found_bot_stores_its_name(client, world, manager) -> None:
    _install(manager, world.discord, _Live(PeerOption("Other Bot", "otherbot", True)))
    r = await _add(client, world.discord, {"peer_id": "79", "agent": "beta"})
    assert r.status_code == 201
    assert (r.json()["name"], r.json()["username"], r.json()["is_bot"]) == (
        "Other Bot",
        "otherbot",
        True,
    )


async def test_found_with_is_bot_none_is_stored_with_its_name(client, world, manager) -> None:
    _install(manager, world.discord, _Live(PeerOption("Maybe", None, None)))
    r = await _add(client, world.discord, {"peer_id": "80"})
    assert r.status_code == 201 and r.json()["name"] == "Maybe" and r.json()["is_bot"] is True


async def test_an_unknown_lookup_stores_the_id_as_given(client, world, manager) -> None:
    _install(manager, world.discord, _Live(error=RuntimeError("boom")))
    r = await _add(client, world.discord, {"peer_id": "81"})
    assert r.status_code == 201 and r.json()["name"] is None and r.json()["is_bot"] is True


async def test_platform_error_text_never_reaches_response_or_log(
    client, world, manager, caplog
) -> None:
    caplog.set_level(logging.DEBUG)
    _install(manager, world.discord, _Live(error=RuntimeError(SENTINEL)))
    r = await _add(client, world.discord, {"peer_id": "82"})
    assert r.status_code == 201
    assert SENTINEL not in r.text
    assert SENTINEL not in caplog.text


async def test_a_row_deleted_between_write_and_read_back_never_500s(
    client, world, monkeypatch
) -> None:
    real = ConnectorEntryRepository.list_peers

    async def empty_after_write(self, connector_id):
        rows = await real(self, connector_id)
        return [] if any(r["peer_id"] == "83" for r in rows) else rows

    monkeypatch.setattr(ConnectorEntryRepository, "list_peers", empty_after_write)
    r = await _add(client, world.stub, {"peer_id": "83"})
    assert r.status_code == 201 and r.json()["peer_id"] == "83"


# ── repository ────────────────────────────────────────────────────────────


async def test_add_bot_writes_is_bot_and_directory_and_drops_a_gone_agent(client, world) -> None:
    repo = await _repo()
    assert await repo.add_bot(world.stub, "5", "alpha", name="B", username="b") is True
    assert await repo.add_bot(world.stub, "5", "alpha") is False
    assert await repo.add_bot(world.stub, "6", "vanished") is True
    peer = await repo.peer(world.stub, "5")
    assert peer is not None and peer.is_bot is True and peer.agent_name == "alpha"
    row = next(p for p in await repo.list_peers(world.stub) if p["peer_id"] == "5")
    assert row["name"] == "B" and row["username"] == "b"
    six = await repo.peer(world.stub, "6")
    assert six is not None and six.agent_name is None


async def test_add_bot_writes_nothing_when_a_row_exists(client, world) -> None:
    repo = await _repo()
    await repo.pair_peer(world.stub, "5", "alpha", name="Person")
    assert await repo.add_bot(world.stub, "5", "beta", name="Overwrite") is False
    peer = await repo.peer(world.stub, "5")
    assert peer is not None and peer.is_bot is False and peer.agent_name == "alpha"
    row = (await repo.list_peers(world.stub))[0]
    assert row["name"] == "Person"


# ── channel_lookup.describe_user ──────────────────────────────────────────


async def test_describe_user_statuses(world, manager, monkeypatch, caplog) -> None:
    cid = world.discord
    assert (await channel_lookup.describe_user(cid, "1")).status == "unknown"  # no client
    _install(manager, cid, object())  # a client without the hook
    assert (await channel_lookup.describe_user(cid, "1")).status == "unknown"
    opt = PeerOption("N", "u", True)
    _install(manager, cid, _Live(opt))
    got = await channel_lookup.describe_user(cid, "1")
    assert (got.status, got.option) == ("found", opt)
    _install(manager, cid, _Live(None))
    got = await channel_lookup.describe_user(cid, "1")
    assert (got.status, got.option) == ("not_found", None)
    caplog.set_level(logging.WARNING)
    _install(manager, cid, _Live(error=RuntimeError(SENTINEL)))
    assert (await channel_lookup.describe_user(cid, "1")).status == "unknown"
    assert SENTINEL not in caplog.text and cid in caplog.text
    monkeypatch.setattr(channel_lookup, "CHANNEL_LOOKUP_TIMEOUT_SECONDS", 0.05)
    _install(manager, cid, _Live(opt, delay=30))
    assert (await channel_lookup.describe_user(cid, "1")).status == "unknown"


async def test_own_user_id_reads_only_a_live_string(world, manager) -> None:
    cid = world.discord
    assert channel_lookup.own_user_id(cid) is None
    _install(manager, cid, _Live(own="5"))
    assert channel_lookup.own_user_id(cid) == "5"
    _install(manager, cid, _Live(own=None))
    assert channel_lookup.own_user_id(cid) is None


# ── the fake Discord, end to end ──────────────────────────────────────────


@pytest.fixture
async def fake():
    running, server, task = await start_fake()
    try:
        yield running
    finally:
        await running.http.aclose()
        server.should_exit = True
        await asyncio.wait_for(task, 10)


async def test_fake_discord_found_bot_found_person_not_found_and_own(
    client, world, manager, fake: Running, tmp_path
) -> None:
    cid = world.discord
    async with discord_client(fake, tmp_path, cid) as (live, _inbound):
        _install(manager, cid, live)
        own = await _add(client, cid, {"peer_id": fake_platforms.BOT_ID})
        assert own.status_code == 422 and _msg(own) == "That's this connector's own bot."
        person = await _add(client, cid, {"peer_id": fake_platforms.FAKE_PERSON_ID})
        assert person.status_code == 422 and "person" in _msg(person)
        missing = await _add(client, cid, {"peer_id": "123"})
        assert missing.status_code == 422 and _msg(missing).startswith("No Discord user")
        ok = await _add(
            client, cid, {"peer_id": fake_platforms.FAKE_OTHER_BOT_ID, "agent": "alpha"}
        )
        assert ok.status_code == 201, ok.text
        assert (ok.json()["name"], ok.json()["username"]) == ("Other Bot", "otherbot")
        assert ok.json()["is_bot"] is True and ok.json()["agent"] == "alpha"
