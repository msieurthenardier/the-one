"""Tests for ``FetchChannelHistoryTool`` (DD-8). Mission 23 Flight 2 Leg 1.

Sortie 23 DD7: history authorizes through ``delivery.authorized_agent_for`` (the same per-entry
rule as send): only the agent that owns the channel's or peer's row reads it.
"""

from __future__ import annotations

import asyncio

import pytest

from the_one.config import settings
from the_one.connectors import registry
from the_one.connectors.base import HistoryMessage
from the_one.connectors.manager import ConnectorManager, set_manager
from the_one.connectors.stub import StubPlugin
from the_one.db.connection import get_connection
from the_one.db.connector_entries import ConnectorEntryRepository
from the_one.db.models import Connector
from the_one.db.repositories import ConnectorDirectoryRepository, ConnectorRepository
from the_one.encryption import get_encryptor
from the_one.tools.connector_history import FetchChannelHistoryTool

# Edge Cases (leg spec): "Stub in unit tests must not leak tasks" — every
# manager created via ``_connected_manager`` below is drained in this
# fixture's teardown.
_created_managers: list[ConnectorManager] = []


@pytest.fixture(autouse=True)
async def _reset():
    StubPlugin.reset_for_test()
    registry.clear_for_test()
    yield
    for mgr in _created_managers:
        await mgr.drain()
    _created_managers.clear()
    StubPlugin.reset_for_test()
    registry.clear_for_test()
    set_manager(None)


@pytest.fixture
async def conn_repo(isolated_db) -> ConnectorRepository:
    conn = await get_connection()
    return ConnectorRepository(conn, get_encryptor(settings.data_dir))


async def _connected_manager(connector: Connector) -> ConnectorManager:
    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager(poll_interval=0.01)
    _created_managers.append(mgr)
    set_manager(mgr)
    mgr.start(connector, get_encryptor(settings.data_dir))
    await asyncio.sleep(0.05)
    return mgr


async def _setup(conn_repo, *, peers=(), channels=()) -> Connector:
    """A connected stub connector with entries; ``(id, agent)`` pairs, agent ``None`` = unowned."""
    connector = Connector(id="c1", name="t", type="stub")
    await conn_repo.create(connector)
    conn = conn_repo.conn
    for _id, agent in (*peers, *channels):
        if agent:
            await conn.execute("INSERT OR IGNORE INTO agents (name) VALUES (?)", (agent,))
    await conn.commit()
    entries = ConnectorEntryRepository(conn)
    for peer_id, agent in peers:
        await entries.pair_peer("c1", peer_id, agent)
    for channel_id, agent in channels:
        await entries.add_channel("c1", channel_id, agent)
    await _connected_manager(connector)
    return connector


_HISTORY = [
    HistoryMessage(peer_id="p1", peer_name="Alice", content="hi", ts="t1"),
    HistoryMessage(peer_id="p1", peer_name="Alice", content="there", ts="t2"),
]


async def test_history_returns_last_n(conn_repo) -> None:
    await _setup(conn_repo, channels=[("ch-1", "agent-a")])
    StubPlugin.history_response = list(_HISTORY)

    tool = FetchChannelHistoryTool(agent_name="agent-a")
    result = await tool.execute(target={"connector_id": "c1", "channel_id": "ch-1"}, limit=1)
    assert "Alice" in result
    assert result.count("Alice") == 1  # limit=1 honored


async def test_history_int_ids_are_coerced_like_their_strings(conn_repo) -> None:
    """Squawk 0453."""
    await _setup(conn_repo, channels=[("12345", "agent-a")], peers=[("777", "agent-a")])
    StubPlugin.history_response = list(_HISTORY)
    tool = FetchChannelHistoryTool(agent_name="agent-a")
    assert "Alice" in await tool.execute(target={"connector_id": "c1", "channel_id": 12345})
    assert "Alice" in await tool.execute(target={"connector_id": "c1", "peer_id": 777})
    other = await FetchChannelHistoryTool(agent_name="agent-b").execute(
        target={"connector_id": "c1", "channel_id": 12345}
    )
    assert "not authorized" in other


@pytest.mark.parametrize("bad", [True, False, 1.5, ["a"], {"a": 1}])
@pytest.mark.parametrize("field", ["channel_id", "peer_id"])
async def test_history_non_string_ids_are_refused_cleanly(conn_repo, field, bad) -> None:
    await _setup(conn_repo, channels=[("12345", "agent-a")], peers=[("777", "agent-a")])
    target: dict = {"connector_id": "c1", "channel_id": "12345"}
    target[field] = bad
    result = await FetchChannelHistoryTool(agent_name="agent-a").execute(target=target)
    assert result.startswith("[error]") and field in result


async def test_history_not_supported_for_client_without_hook(conn_repo, monkeypatch) -> None:
    """A plugin/client without the OPTIONAL ``history`` hook (DD-8) gets a
    clean "not supported" result rather than an ``AttributeError``."""
    from the_one.connectors.stub import StubClient

    monkeypatch.delattr(StubClient, "history")
    await _setup(conn_repo, channels=[("ch-1", "agent-a")])

    tool = FetchChannelHistoryTool(agent_name="agent-a")
    result = await tool.execute(target={"connector_id": "c1", "channel_id": "ch-1"})
    assert "not supported" in result


async def test_history_authorization_matrix_for_channels(conn_repo) -> None:
    """Owner reads; another agent, an unowned row and an unknown channel are refused."""
    await _setup(conn_repo, channels=[("ch-1", "agent-a"), ("free", None)])
    StubPlugin.history_response = list(_HISTORY)

    def read(agent: str, channel: str):
        return FetchChannelHistoryTool(agent_name=agent).execute(
            target={"connector_id": "c1", "channel_id": channel}
        )

    assert "Alice" in await read("agent-a", "ch-1")
    for agent, channel in (("agent-b", "ch-1"), ("agent-a", "free"), ("agent-a", "nope")):
        result = await read(agent, channel)
        assert "[error]" in result and "not authorized" in result, (agent, channel)


async def test_history_authorization_matrix_for_peers(conn_repo) -> None:
    await _setup(conn_repo, peers=[("p-1", "agent-a"), ("p-free", None)])
    StubPlugin.history_response = list(_HISTORY)

    def read(agent: str, peer: str):
        return FetchChannelHistoryTool(agent_name=agent).execute(
            target={"connector_id": "c1", "peer_id": peer}
        )

    assert "Alice" in await read("agent-a", "p-1")
    for agent, peer in (("agent-b", "p-1"), ("agent-a", "p-free"), ("agent-a", "stranger")):
        result = await read(agent, peer)
        assert "[error]" in result and "not authorized" in result, (agent, peer)


async def test_history_of_a_thread_authorizes_through_its_parent(conn_repo) -> None:
    await _setup(conn_repo, channels=[("ch-1", "agent-a")])
    await ConnectorDirectoryRepository(conn_repo.conn).upsert(
        connector_id="c1",
        kind="channel",
        platform_id="th-1",
        thread_id="th-1",
        display_name="a thread",
        username=None,
        parent_id="ch-1",
    )
    StubPlugin.history_response = list(_HISTORY)
    target = {"connector_id": "c1", "channel_id": "th-1"}
    assert "Alice" in await FetchChannelHistoryTool(agent_name="agent-a").execute(target=target)
    other = await FetchChannelHistoryTool(agent_name="agent-b").execute(target=target)
    assert "[error]" in other


async def test_history_unknown_connector_refused(conn_repo) -> None:
    tool = FetchChannelHistoryTool(agent_name="default")
    result = await tool.execute(target={"connector_id": "does-not-exist", "channel_id": "ch-1"})
    assert "[error]" in result
