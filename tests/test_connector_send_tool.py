"""Tests for ``SendToPlatformChannelTool`` — DD-4 binding-derived
authorization matrix, plus the shared-constant pin test (Flight 1
debrief landmine: ``llm/base.py``'s hardcoded tool name + prefix must
match this module's constants). Mission 23 Flight 2 Leg 1.
"""

from __future__ import annotations

import asyncio
import inspect

import pytest

from the_one.agent._context import current_chat_session_id
from the_one.agent.config import AgentConfig
from the_one.config import settings
from the_one.connectors import registry
from the_one.connectors.base import ChannelTarget, PeerTarget
from the_one.connectors.manager import ConnectorManager, set_manager
from the_one.connectors.stub import StubPlugin
from the_one.db.connection import get_connection
from the_one.db.connector_entries import ConnectorEntryRepository
from the_one.db.models import ChatSession, Connector
from the_one.db.repositories import ChatSessionRepository, ConnectorRepository, SQLiteAgentStore
from the_one.encryption import get_encryptor
from the_one.tools.connector_send import (
    PLATFORM_SEND_OK_PREFIX,
    SEND_TO_PLATFORM_CHANNEL_TOOL_NAME,
    SendToPlatformChannelTool,
)


def test_shared_constants_pin_llm_base_literals() -> None:
    """The Flight 1 debrief landmine: ``llm/base.py``'s
    ``tag_post_step_visibility`` hardcodes the tool name and the
    success-prefix as inline literals (layering forbids ``llm/`` importing
    ``tools/``). This test pins that both literals still equal this
    module's exported constants, by inspecting the function's source."""
    from the_one.llm.base import tag_post_step_visibility

    source = inspect.getsource(tag_post_step_visibility)
    assert f'"{SEND_TO_PLATFORM_CHANNEL_TOOL_NAME}"' in source
    assert f'"{PLATFORM_SEND_OK_PREFIX}"' in source


def test_shared_constants_pin_inbound_literals() -> None:
    """DD-10 (Mission 23 Flight 3): ``connectors/inbound.py``'s auto-reply
    skip rule needs the same two literals, inlined for the same layering
    reason (``tools/`` depends on ``connectors/``, so ``connectors/``
    importing back from ``tools/`` would cycle). Pins the module-level
    literals stay in sync with this module's exported constants."""
    from the_one.connectors import inbound

    assert inbound._SEND_TO_PLATFORM_CHANNEL_TOOL_NAME == SEND_TO_PLATFORM_CHANNEL_TOOL_NAME
    assert inbound._PLATFORM_SEND_OK_PREFIX == PLATFORM_SEND_OK_PREFIX


# Edge Cases (leg spec): "Stub in unit tests must not leak tasks" — every
# manager created via ``_connected_manager`` below is drained in this
# fixture's teardown, mirroring the explicit start/stop discipline the
# manager-lifecycle tests use directly.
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


@pytest.fixture
async def chat_repo(isolated_db) -> ChatSessionRepository:
    conn = await get_connection()
    return ChatSessionRepository(conn)


async def _connected_manager(connector: Connector) -> ConnectorManager:
    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager(poll_interval=0.01)
    _created_managers.append(mgr)
    set_manager(mgr)
    mgr.start(connector, get_encryptor(settings.data_dir))
    await asyncio.sleep(0.05)
    return mgr


def _tool(agent_name: str) -> SendToPlatformChannelTool:
    return SendToPlatformChannelTool(agent_name=agent_name)


async def _seed_session(chat_repo: ChatSessionRepository, **overrides: object) -> ChatSession:
    """Create a ``chat_sessions`` row for a DD-11 default-resolution test.
    ``agent_name`` FKs to ``agents`` (schema NOT NULL/REFERENCES), so this
    also seeds a matching agent row -- unrelated to the tool-calling
    ``agent_name`` the test passes to ``_tool()``."""
    base: dict = dict(
        id="sess-1",
        agent_name="session-owner",
        title="t",
        connector_id=None,
        channel_id=None,
        thread_id=None,
        peer_id=None,
    )
    base.update(overrides)
    await SQLiteAgentStore(chat_repo.conn).save(AgentConfig(name=base["agent_name"]))
    session = ChatSession(**base)
    await chat_repo.create(session)
    return session


async def _own(conn_repo, cid: str, *, peers=(), channels=()) -> None:
    """Switch entries on: ``peers`` / ``channels`` are ``(id, agent)`` pairs (agent ``None``
    leaves the row unowned). Creates the agent rows."""
    conn = conn_repo.conn
    for _id, agent in (*peers, *channels):
        if agent:
            await conn.execute("INSERT OR IGNORE INTO agents (name) VALUES (?)", (agent,))
    await conn.commit()
    entries = ConnectorEntryRepository(conn)
    for peer_id, agent in peers:
        await entries.pair_peer(cid, peer_id, agent)
    for channel_id, agent in channels:
        await entries.add_channel(cid, channel_id, agent)


async def _setup(conn_repo, *, peers=(), channels=()) -> Connector:
    connector = Connector(id="c1", name="t", type="stub")
    await conn_repo.create(connector)
    await _own(conn_repo, "c1", peers=peers, channels=channels)
    await _connected_manager(connector)
    return connector


async def test_owned_channel_owner_allowed(conn_repo) -> None:
    await _setup(conn_repo, channels=[("ch-1", "agent-a")])

    result = await _tool("agent-a").execute(
        target={"connector_id": "c1", "channel_id": "ch-1"}, content="hi"
    )
    assert result.startswith(PLATFORM_SEND_OK_PREFIX)
    assert StubPlugin.outbound_records[0][0] == ChannelTarget(
        connector_id="c1", channel_id="ch-1", thread_id=None
    )


async def test_channel_owned_by_another_agent_is_refused(conn_repo) -> None:
    await _setup(conn_repo, channels=[("ch-1", "agent-a")])

    for other in ("default", "agent-b"):
        result = await _tool(other).execute(
            target={"connector_id": "c1", "channel_id": "ch-1"}, content="hi"
        )
        assert "[error]" in result and "not authorized" in result
    assert StubPlugin.outbound_records == []


async def test_unowned_and_unknown_channels_are_refused_for_every_agent(conn_repo) -> None:
    """DD7: no row, or a row nobody owns, is refused: nobody can send there."""
    await _setup(conn_repo, channels=[("free-ch", None), ("ch-1", "agent-a")])

    for channel in ("free-ch", "unknown-ch"):
        for agent in ("agent-a", "agent-b"):
            result = await _tool(agent).execute(
                target={"connector_id": "c1", "channel_id": channel}, content="hi"
            )
            assert "[error]" in result and "not authorized" in result
    assert StubPlugin.outbound_records == []


async def test_thread_authorizes_through_its_parent_channel(conn_repo) -> None:
    from the_one.db.repositories import ConnectorDirectoryRepository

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
    ok = await _tool("agent-a").execute(
        target={"connector_id": "c1", "channel_id": "th-1"}, content="hi"
    )
    assert ok.startswith(PLATFORM_SEND_OK_PREFIX)
    refused = await _tool("agent-b").execute(
        target={"connector_id": "c1", "channel_id": "th-1"}, content="hi"
    )
    assert "[error]" in refused
    explicit = await _tool("agent-a").execute(
        target={"connector_id": "c1", "channel_id": "ch-1", "thread_id": "th-1"}, content="hi"
    )
    assert explicit.startswith(PLATFORM_SEND_OK_PREFIX)
    assert [r[0] for r in StubPlugin.outbound_records] == [
        ChannelTarget("c1", "th-1", None),
        ChannelTarget("c1", "ch-1", "th-1"),
    ]


async def test_explicit_thread_id_must_belong_to_the_authorized_channel(conn_repo) -> None:
    """A ``thread_id`` is posted to as an id of its own, so it is authorized too: the
    directory must know it with ``parent_id == channel_id``. Nothing is sent otherwise."""
    from the_one.db.repositories import ConnectorDirectoryRepository

    await _setup(
        conn_repo,
        channels=[("ch-a", "agent-a"), ("ch-b", "agent-b"), ("free-ch", None)],
    )
    directory = ConnectorDirectoryRepository(conn_repo.conn)
    for pid, parent in (("th-a", "ch-a"), ("th-b", "ch-b"), ("ch-a", None), ("ch-b", None)):
        await directory.upsert(
            connector_id="c1",
            kind="channel",
            platform_id=pid,
            thread_id=pid if parent else None,
            display_name=pid,
            username=None,
            parent_id=parent,
        )

    for bad in ("ch-b", "free-ch", "th-b", "no-such-thread", "ch-a"):
        result = await _tool("agent-a").execute(
            target={"connector_id": "c1", "channel_id": "ch-a", "thread_id": bad}, content="hi"
        )
        assert "[error]" in result and "not authorized" in result, bad
    assert StubPlugin.outbound_records == []

    ok = await _tool("agent-a").execute(
        target={"connector_id": "c1", "channel_id": "ch-a", "thread_id": "th-a"}, content="hi"
    )
    assert ok.startswith(PLATFORM_SEND_OK_PREFIX)
    assert [r[0] for r in StubPlugin.outbound_records] == [ChannelTarget("c1", "ch-a", "th-a")]


async def test_dm_to_an_owned_peer_is_allowed_for_the_owner_only(conn_repo) -> None:
    await _setup(conn_repo, peers=[("peer-1", "agent-a")])

    result = await _tool("agent-a").execute(
        target={"connector_id": "c1", "peer_id": "peer-1"}, content="hi"
    )
    assert result.startswith(PLATFORM_SEND_OK_PREFIX)
    assert StubPlugin.outbound_records[0][0] == PeerTarget(connector_id="c1", peer_id="peer-1")
    other = await _tool("agent-b").execute(
        target={"connector_id": "c1", "peer_id": "peer-1"}, content="hi"
    )
    assert "[error]" in other and "not authorized" in other
    assert len(StubPlugin.outbound_records) == 1


async def test_dm_to_an_unowned_or_unknown_peer_is_refused(conn_repo) -> None:
    await _setup(conn_repo, peers=[("free-peer", None), ("peer-1", "agent-a")])

    for peer in ("free-peer", "stranger"):
        result = await _tool("agent-a").execute(
            target={"connector_id": "c1", "peer_id": peer}, content="hi"
        )
        assert "[error]" in result and "not authorized" in result
    assert StubPlugin.outbound_records == []


async def test_a_peer_id_is_not_a_channel_id_nor_the_reverse(conn_repo) -> None:
    """A Telegram DM uses one id for both; each kind authorizes through its own table."""
    await _setup(conn_repo, peers=[("same-id", "agent-a")], channels=[("room", "agent-b")])

    as_channel = await _tool("agent-a").execute(
        target={"connector_id": "c1", "channel_id": "same-id"}, content="hi"
    )
    as_peer = await _tool("agent-b").execute(
        target={"connector_id": "c1", "peer_id": "room"}, content="hi"
    )
    assert "[error]" in as_channel and "[error]" in as_peer


async def test_a_deleted_owner_leaves_the_entry_unowned_and_refused(conn_repo) -> None:
    await _setup(conn_repo, channels=[("ch-1", "agent-a")])
    await SQLiteAgentStore(conn_repo.conn).delete("agent-a")

    result = await _tool("agent-a").execute(
        target={"connector_id": "c1", "channel_id": "ch-1"}, content="hi"
    )
    assert "[error]" in result
    assert StubPlugin.outbound_records == []


async def test_result_carries_platform_send_ok_prefix(conn_repo) -> None:
    await _setup(conn_repo, channels=[("ch-1", "agent-a")])

    result = await _tool("agent-a").execute(
        target={"connector_id": "c1", "channel_id": "ch-1"}, content="hello"
    )
    assert result.startswith(PLATFORM_SEND_OK_PREFIX)


async def test_int_ids_are_coerced_and_authorized_like_their_strings(conn_repo) -> None:
    """Squawk 0453: a numeric channel or peer id is its decimal string."""
    await _setup(conn_repo, channels=[("12345", "agent-a")], peers=[("777", "agent-a")])

    chan = await _tool("agent-a").execute(
        target={"connector_id": "c1", "channel_id": 12345}, content="hi"
    )
    assert chan.startswith(PLATFORM_SEND_OK_PREFIX)
    dm = await _tool("agent-a").execute(target={"connector_id": "c1", "peer_id": 777}, content="hi")
    assert dm.startswith(PLATFORM_SEND_OK_PREFIX)
    other = await _tool("agent-b").execute(
        target={"connector_id": "c1", "channel_id": 12345}, content="hi"
    )
    assert "not authorized" in other
    assert [r[0] for r in StubPlugin.outbound_records] == [
        ChannelTarget("c1", "12345", None),
        PeerTarget("c1", "777"),
    ]


@pytest.mark.parametrize("bad", [True, False, 1.5, ["a"], {"a": 1}])
@pytest.mark.parametrize("field", ["channel_id", "peer_id", "thread_id"])
async def test_non_string_ids_are_refused_cleanly(conn_repo, field, bad) -> None:
    await _setup(conn_repo, channels=[("12345", "agent-a")], peers=[("777", "agent-a")])
    target: dict = {"connector_id": "c1", "channel_id": "12345"}
    target[field] = bad
    result = await _tool("agent-a").execute(target=target, content="hi")
    assert result.startswith("[error]") and field in result
    assert StubPlugin.outbound_records == []


async def test_target_requires_exactly_one_of_channel_or_peer() -> None:
    tool = _tool("default")
    both = await tool.execute(
        target={"connector_id": "c1", "channel_id": "ch-1", "peer_id": "p1"}, content="hi"
    )
    assert "[error]" in both
    neither = await tool.execute(target={"connector_id": "c1"}, content="hi")
    assert "[error]" in neither


async def test_unknown_connector_refused(conn_repo) -> None:
    tool = _tool("default")
    result = await tool.execute(
        target={"connector_id": "does-not-exist", "channel_id": "ch-1"}, content="hi"
    )
    assert "[error]" in result


def test_tool_name_pinned() -> None:
    assert SendToPlatformChannelTool.name == SEND_TO_PLATFORM_CHANNEL_TOOL_NAME
    assert SendToPlatformChannelTool.name == "send_to_platform_channel"


# ── DD-11: target defaults to the session's own binding ──────────────────


def test_schema_target_optional() -> None:
    """(f) ``target`` is no longer in the schema's ``required`` list;
    ``content`` still is."""
    schema = _tool("default").to_schema()
    assert schema["parameters"]["required"] == ["content"]
    assert "target" in schema["parameters"]["properties"]


async def test_default_target_channel_keyed_session(conn_repo, chat_repo) -> None:
    """(a) omitted target, channel-keyed session -> ChannelTarget incl.
    thread_id passthrough."""
    from the_one.db.repositories import ConnectorDirectoryRepository

    await _setup(conn_repo, channels=[("ch-1", "agent-a")])
    # the inbound pipeline's directory upsert: the session's thread is a known thread of ch-1
    await ConnectorDirectoryRepository(conn_repo.conn).upsert(
        connector_id="c1",
        kind="channel",
        platform_id="th-1",
        thread_id="th-1",
        display_name="a thread",
        username=None,
        parent_id="ch-1",
    )
    await _seed_session(
        chat_repo, id="sess-a", connector_id="c1", channel_id="ch-1", thread_id="th-1"
    )

    token = current_chat_session_id.set("sess-a")
    try:
        result = await _tool("agent-a").execute(content="hi")
    finally:
        current_chat_session_id.reset(token)

    assert result.startswith(PLATFORM_SEND_OK_PREFIX)
    assert StubPlugin.outbound_records[0][0] == ChannelTarget(
        connector_id="c1", channel_id="ch-1", thread_id="th-1"
    )


async def test_default_target_peer_keyed_session(conn_repo, chat_repo) -> None:
    """(b) omitted target, DM/peer-keyed session (no channel_id) -> PeerTarget."""
    await _setup(conn_repo, peers=[("peer-1", "agent-a")])
    await _seed_session(chat_repo, id="sess-b", connector_id="c1", peer_id="peer-1")

    token = current_chat_session_id.set("sess-b")
    try:
        result = await _tool("agent-a").execute(content="hi")
    finally:
        current_chat_session_id.reset(token)

    assert result.startswith(PLATFORM_SEND_OK_PREFIX)
    assert StubPlugin.outbound_records[0][0] == PeerTarget(connector_id="c1", peer_id="peer-1")


async def test_default_target_no_session_context_errors() -> None:
    """(c) omitted target, no session context at all -> error, no send."""
    token = current_chat_session_id.set(None)
    try:
        result = await _tool("default").execute(content="hi")
    finally:
        current_chat_session_id.reset(token)

    assert "[error]" in result
    assert "no active session context" in result
    assert StubPlugin.outbound_records == []


async def test_default_target_unknown_session_id_errors(isolated_db) -> None:
    """A session id set on the ContextVar that no longer resolves in the DB
    (e.g. a stale/garbage-collected id) behaves the same as no session
    context — a clear error, never a crash."""
    token = current_chat_session_id.set("does-not-exist")
    try:
        result = await _tool("default").execute(content="hi")
    finally:
        current_chat_session_id.reset(token)

    assert "[error]" in result
    assert "no active session context" in result
    assert StubPlugin.outbound_records == []


async def test_default_target_non_connector_session_errors(chat_repo) -> None:
    """(d) omitted target, non-connector session (keying columns None) ->
    error, no send."""
    await _seed_session(chat_repo, id="sess-c", connector_id=None)

    token = current_chat_session_id.set("sess-c")
    try:
        result = await _tool("default").execute(content="hi")
    finally:
        current_chat_session_id.reset(token)

    assert "[error]" in result
    assert "not bound to a platform conversation" in result
    assert StubPlugin.outbound_records == []


async def test_default_target_connector_session_no_keying_errors(chat_repo) -> None:
    """Defensive edge case: a connector_id-bearing row with neither
    channel_id nor peer_id set is treated the same as non-connector-bound
    (shouldn't occur via ``resolve_session`` in practice, but the tool must
    not guess)."""
    await _seed_session(chat_repo, id="sess-d", connector_id="c1")

    token = current_chat_session_id.set("sess-d")
    try:
        result = await _tool("default").execute(content="hi")
    finally:
        current_chat_session_id.reset(token)

    assert "[error]" in result
    assert "not bound to a platform conversation" in result


async def test_default_target_channel_authorization_enforced(conn_repo, chat_repo) -> None:
    """(e) a defaulted channel target still runs the existing authorization
    check -- an unauthorized agent is refused the same as an explicit
    target would be."""
    await _setup(conn_repo, channels=[("ch-1", "agent-a")])
    await _seed_session(chat_repo, id="sess-e", connector_id="c1", channel_id="ch-1")

    token = current_chat_session_id.set("sess-e")
    try:
        result = await _tool("someone-else").execute(content="hi")
    finally:
        current_chat_session_id.reset(token)

    assert "[error]" in result
    assert StubPlugin.outbound_records == []


async def test_default_target_dm_authorization_enforced(conn_repo, chat_repo) -> None:
    """(e) a defaulted DM target still runs the ownership check -- a peer whose
    row another agent now owns is refused the same as an explicit target."""
    await _setup(conn_repo, peers=[("peer-1", "agent-a")])
    await _seed_session(chat_repo, id="sess-f", connector_id="c1", peer_id="peer-1")

    token = current_chat_session_id.set("sess-f")
    try:
        result = await _tool("default").execute(content="hi")
    finally:
        current_chat_session_id.reset(token)

    assert "[error]" in result
    assert "not authorized" in result
    assert StubPlugin.outbound_records == []


async def test_explicit_target_still_works_channel(conn_repo, chat_repo) -> None:
    """(e) explicit target unchanged -- even with an active (unrelated)
    session context, an explicit target overrides defaulting entirely."""
    await _setup(conn_repo, channels=[("ch-1", "agent-a")])
    await _seed_session(chat_repo, id="sess-g", connector_id="c1", channel_id="other-ch")

    token = current_chat_session_id.set("sess-g")
    try:
        result = await _tool("agent-a").execute(
            target={"connector_id": "c1", "channel_id": "ch-1"}, content="hi"
        )
    finally:
        current_chat_session_id.reset(token)

    assert result.startswith(PLATFORM_SEND_OK_PREFIX)
    assert StubPlugin.outbound_records[0][0] == ChannelTarget(
        connector_id="c1", channel_id="ch-1", thread_id=None
    )


# ── AC-7: keying_to_target — the DD-8 extraction's own unit tests ────────


def _keying_session(**overrides: object) -> ChatSession:
    base: dict = dict(
        id="sess-x",
        agent_name="bot",
        title="t",
        connector_id=None,
        channel_id=None,
        thread_id=None,
        peer_id=None,
    )
    base.update(overrides)
    return ChatSession(**base)


def test_keying_to_target_peer_keyed() -> None:
    from the_one.connectors.base import keying_to_target

    session = _keying_session(connector_id="c1", peer_id="peer-1")
    assert keying_to_target(session) == PeerTarget(connector_id="c1", peer_id="peer-1")


def test_keying_to_target_channel_keyed() -> None:
    from the_one.connectors.base import keying_to_target

    session = _keying_session(connector_id="c1", channel_id="ch-1")
    assert keying_to_target(session) == ChannelTarget(
        connector_id="c1", channel_id="ch-1", thread_id=None
    )


def test_keying_to_target_channel_keyed_with_thread() -> None:
    from the_one.connectors.base import keying_to_target

    session = _keying_session(connector_id="c1", channel_id="ch-1", thread_id="th-1")
    assert keying_to_target(session) == ChannelTarget(
        connector_id="c1", channel_id="ch-1", thread_id="th-1"
    )


def test_keying_to_target_non_connector_session_returns_none() -> None:
    from the_one.connectors.base import keying_to_target

    session = _keying_session(connector_id=None)
    assert keying_to_target(session) is None


def test_keying_to_target_degenerate_connector_bound_keyless_returns_none() -> None:
    """The degenerate branch that moved here from
    ``connector_send.py``'s old inline implementation: connector_id set,
    but neither channel_id nor peer_id — the helper must not guess."""
    from the_one.connectors.base import keying_to_target

    session = _keying_session(connector_id="c1")
    assert keying_to_target(session) is None


def test_keying_to_target_channel_takes_priority_over_peer() -> None:
    """Mirrors resolve_session's keying: channel_id is the primary
    keying column, so a row carrying both resolves to a ChannelTarget."""
    from the_one.connectors.base import keying_to_target

    session = _keying_session(connector_id="c1", channel_id="ch-1", peer_id="peer-1")
    assert keying_to_target(session) == ChannelTarget(
        connector_id="c1", channel_id="ch-1", thread_id=None
    )


# --- M35 F3 L3: visuals through the send tool and the stub ---------------------------------


def _visual_chart(title: str) -> str:
    import json

    spec = {
        "type": "bar",
        "title": title,
        "x": {"values": ["a", "b"]},
        "series": [{"values": [1, 2]}],
    }
    return "```chart\n" + json.dumps(spec) + "\n```\n"


async def _stub_connector(conn_repo) -> None:
    await _setup(conn_repo, channels=[("ch-1", "agent-a")])


async def test_send_tool_with_charts_reports_images_and_records_them(conn_repo) -> None:
    await _stub_connector(conn_repo)
    content = "look\n" + _visual_chart("One") + _visual_chart("Two")
    result = await _tool("agent-a").execute(
        target={"connector_id": "c1", "channel_id": "ch-1"}, content=content
    )
    assert result.startswith(PLATFORM_SEND_OK_PREFIX)
    assert result.endswith("(msg_id=stub-msg-id) (2 images)")
    (rec,) = StubPlugin.outbound_records
    assert rec[1].startswith("look\n\U0001f4ca Chart: One (below)\n")
    assert [i.title for i in rec.images] == ["One", "Two"]
    assert all(i.data.startswith(b"\x89PNG") for i in rec.images)


async def test_send_tool_one_image_is_singular(conn_repo) -> None:
    await _stub_connector(conn_repo)
    result = await _tool("agent-a").execute(
        target={"connector_id": "c1", "channel_id": "ch-1"}, content=_visual_chart("One")
    )
    assert result.endswith("(msg_id=stub-msg-id) (1 image)")


async def test_send_tool_plain_text_string_is_unchanged(conn_repo) -> None:
    await _stub_connector(conn_repo)
    result = await _tool("agent-a").execute(
        target={"connector_id": "c1", "channel_id": "ch-1"}, content="hi"
    )
    assert result == f"{PLATFORM_SEND_OK_PREFIX} sent to c1:ch-1: 'hi' (msg_id=stub-msg-id)"
    assert StubPlugin.outbound_records == [
        (ChannelTarget(connector_id="c1", channel_id="ch-1"), "hi")
    ]
    assert not hasattr(StubPlugin.outbound_records[0], "images")


async def test_send_tool_upload_error_then_failed_resend_is_an_error_string(conn_repo) -> None:
    from the_one.connectors.base import ConnectorClientError, VisualUploadError

    await _stub_connector(conn_repo)
    StubPlugin.send_visual_should_raise = VisualUploadError("HTTP 400")
    result = await _tool("agent-a").execute(
        target={"connector_id": "c1", "channel_id": "ch-1"}, content=_visual_chart("One")
    )
    # the text resend through plain send succeeded: no image, today's success form
    assert result.startswith(PLATFORM_SEND_OK_PREFIX)
    assert "image" not in result.split("(msg_id")[1]
    StubPlugin.send_should_raise = ConnectorClientError("down")
    result = await _tool("agent-a").execute(
        target={"connector_id": "c1", "channel_id": "ch-1"}, content=_visual_chart("One")
    )
    assert result == "[error] ConnectorClientError: down"


async def test_stub_visual_record_is_a_tuple_for_every_reader() -> None:
    from the_one.connectors.stub import StubClient, StubVisualRecord
    from the_one.visuals.outbound import OutboundImage

    img = OutboundImage("chart-1.png", b"x", "T", 1, 1, "```chart\n```")
    t = ChannelTarget(connector_id="c", channel_id="h")
    rec = StubVisualRecord(t, "txt", [img])
    assert isinstance(rec, tuple) and rec.images == (img,)
    a, b = rec
    assert (a, b) == (t, "txt")
    assert rec == (t, "txt")
    assert rec[0] is t and rec[1] == "txt" and rec[:1] == (t,) and len(rec) == 2

    client = StubClient("acct")
    StubPlugin.outbound_records.append((t, "plain"))
    result = await client.send_visual(t, "with", [img])
    assert result.details == {"images_sent": 1, "images_failed": 0}
    assert [c for _, c in StubPlugin.outbound_records] == ["plain", "with"]
    assert StubPlugin.outbound_records[1].images == (img,)
    assert StubPlugin.outbound_records[:1] == [(t, "plain")]
    StubPlugin.outbound_records.clear()
    assert StubPlugin.outbound_records == []


async def test_stub_send_visual_raise_order_and_reset() -> None:
    from the_one.connectors.stub import StubClient

    client = StubClient("acct")
    t = ChannelTarget(connector_id="c", channel_id="h")
    StubPlugin.send_visual_should_raise = RuntimeError("visual")
    with pytest.raises(RuntimeError, match="visual"):
        await client.send_visual(t, "x", [])
    StubPlugin.send_should_raise = RuntimeError("send")
    with pytest.raises(RuntimeError, match="send"):  # send_should_raise wins
        await client.send_visual(t, "x", [])
    assert StubPlugin.outbound_records == []
    StubPlugin.reset_for_test()
    assert StubPlugin.send_visual_should_raise is None
