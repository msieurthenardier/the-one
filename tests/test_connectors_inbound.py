"""Tests for ``the_one.connectors.inbound`` — admission, pairing, ``/new``,
reply policy, session resolution, concurrency, and the full stub round
trip (DD-1, DD-3, DD-4, DD-5, DD-6). Mission 23 Flight 2 Leg 1.

Session-resolution scenarios are ported from the pre-reset
``tests/test_connectors_session.py`` (git ref ``138025e^``), trimmed of
the plugin ``normalize_session_key`` / ``display_channel`` hooks DD-5
deliberately does not resurrect — this design keys directly off the
envelope's own fields.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from conftest import FakeLLM

from the_one.agent.config import AgentConfig
from the_one.agent.factory import AgentFactory, set_factory
from the_one.agent.platform_prompt import Capabilities, render_platform
from the_one.config import settings
from the_one.connectors import registry
from the_one.connectors.base import ChannelTarget, ConnectorClientError, InboundEnvelope, PeerTarget
from the_one.connectors.inbound import (
    _DEFAULT_CONTINUATION_SECONDS,
    _resolve_continuation_seconds,
    dispatch_inbound,
    resolve_session,
    should_reply,
)
from the_one.connectors.manager import ConnectorManager, set_manager
from the_one.connectors.stub import StubPlugin
from the_one.db.codec import decode_messages
from the_one.db.connection import get_connection
from the_one.db.connector_entries import ConnectorEntryRepository
from the_one.db.models import ChatSession, Connector, LLMProviderConfig
from the_one.db.repositories import (
    AgentRuleRepository,
    ChatSessionRepository,
    ConnectorDirectoryRepository,
    ConnectorRepository,
    LLMProviderRepository,
    SQLiteAgentStore,
)
from the_one.encryption import get_encryptor
from the_one.llm.base import OPERATOR_VISIBILITY, Message, Role, ToolCall
from the_one.sessions import session_locks


def _envelope(**overrides) -> InboundEnvelope:
    base = dict(
        platform="stub",
        connector_id="conn-1",
        channel_id="ch-1",
        thread_id=None,
        peer_id="peer-1",
        peer_name="Alice",
        text="hello",
        is_dm=False,
        mentions_bot=False,
    )
    base.update(overrides)
    return InboundEnvelope(**base)


def _connector(config: dict | None = None, **kwargs) -> Connector:
    return Connector(id="conn-1", name="Test", type="stub", config=config or {}, **kwargs)


def test_inbound_envelope_direct_construction_defaults_peer_username_to_none() -> None:
    """AC-4's third construction site: a direct construction that omits
    ``peer_username`` (additive, defaulted field) gets ``None``."""
    envelope = _envelope()
    assert envelope.peer_username is None


@pytest.fixture(autouse=True)
def _reset_stub_and_registry():
    StubPlugin.reset_for_test()
    registry.clear_for_test()
    yield
    StubPlugin.reset_for_test()
    registry.clear_for_test()
    set_factory(None)
    set_manager(None)


# ── reply policy matrix (DD-6, DD4: a channel replies on a mention OR its always_listen) ──


def test_should_reply_true_for_dm() -> None:
    assert should_reply(_envelope(is_dm=True, mentions_bot=False), False) is True


def test_should_reply_true_for_mention() -> None:
    assert should_reply(_envelope(is_dm=False, mentions_bot=True), False) is True


def test_should_reply_true_for_an_always_listen_channel() -> None:
    assert should_reply(_envelope(is_dm=False, mentions_bot=False), True) is True


def test_should_reply_false_when_none_apply() -> None:
    assert should_reply(_envelope(is_dm=False, mentions_bot=False), False) is False


# ── continuation-seconds resolution ──────────────────────────────────────


def test_resolve_continuation_seconds_override_beats_env_and_default(monkeypatch) -> None:
    monkeypatch.setenv("THE_ONE_SESSION_CONTINUATION_SECONDS", "120")
    assert _resolve_continuation_seconds(override=60) == 60


def test_resolve_continuation_seconds_env_beats_default(monkeypatch) -> None:
    monkeypatch.setenv("THE_ONE_SESSION_CONTINUATION_SECONDS", "120")
    assert _resolve_continuation_seconds() == 120


def test_resolve_continuation_seconds_default_when_no_env(monkeypatch) -> None:
    monkeypatch.delenv("THE_ONE_SESSION_CONTINUATION_SECONDS", raising=False)
    assert _resolve_continuation_seconds() == _DEFAULT_CONTINUATION_SECONDS == 86400


def test_resolve_continuation_seconds_non_int_env_falls_back(monkeypatch) -> None:
    monkeypatch.setenv("THE_ONE_SESSION_CONTINUATION_SECONDS", "not-a-number")
    assert _resolve_continuation_seconds() == _DEFAULT_CONTINUATION_SECONDS


def test_resolve_continuation_seconds_env_read_at_call_time(monkeypatch) -> None:
    monkeypatch.delenv("THE_ONE_SESSION_CONTINUATION_SECONDS", raising=False)
    assert _resolve_continuation_seconds() == 86400
    monkeypatch.setenv("THE_ONE_SESSION_CONTINUATION_SECONDS", "3600")
    assert _resolve_continuation_seconds() == 3600


# ── DB-backed fixtures ────────────────────────────────────────────────────


@pytest.fixture
async def conn(isolated_db):
    return await get_connection()


@pytest.fixture
def chat_repo(conn) -> ChatSessionRepository:
    return ChatSessionRepository(conn)


@pytest.fixture
def conn_repo(conn) -> ConnectorRepository:
    return ConnectorRepository(conn, get_encryptor(settings.data_dir))


@pytest.fixture
def dir_repo(conn) -> ConnectorDirectoryRepository:
    return ConnectorDirectoryRepository(conn)


@pytest.fixture
async def seeded_agent(conn) -> str:
    await SQLiteAgentStore(conn).save(AgentConfig(name="bot"))
    return "bot"


async def _own(
    conn_repo, *, peers=(), channels=(), agent: str = "bot", always_listen: bool = True
) -> None:
    """Switch peers (paired) and channels on for ``agent`` on ``conn-1``.

    Call after the connector row exists. The agent row is created bare when absent; a later
    ``AgentStore.save`` upserts it without touching the entry rows."""
    conn = conn_repo.conn
    await conn.execute("INSERT OR IGNORE INTO agents (name) VALUES (?)", (agent,))
    await conn.commit()
    entries = ConnectorEntryRepository(conn)
    for peer_id in peers:
        await entries.pair_peer("conn-1", peer_id, agent)
    for channel_id in channels:
        await entries.add_channel("conn-1", channel_id, agent, always_listen=always_listen)


# ── resolve_session — ported scenarios (DD-5) ────────────────────────────


async def test_resolve_session_creates_new_row_on_first_contact(chat_repo, seeded_agent) -> None:
    envelope = _envelope(channel_id="ch-1", thread_id=None, peer_id="peer-1")
    connector = _connector()

    before = datetime.now(timezone.utc)
    session = await resolve_session(envelope, connector, chat_repo, agent_name=seeded_agent)
    after = datetime.now(timezone.utc)

    assert session.agent_name == "bot"
    assert session.platform == "stub"
    assert session.connector_id == "conn-1"
    assert session.channel_id == "ch-1"
    assert session.thread_id is None
    assert session.peer_id == "peer-1"
    assert session.session_metadata is None
    assert session.messages == "[]"
    assert session.title == "ch-1"
    assert len(session.id) == 32
    parsed = datetime.fromisoformat(session.last_inbound_at)
    assert before <= parsed <= after

    loaded = await chat_repo.get(session.id)
    assert loaded.id == session.id


async def test_resolve_session_dm_title(chat_repo, seeded_agent) -> None:
    envelope = _envelope(is_dm=True, peer_name="Bob", channel_id="dm-bob")
    session = await resolve_session(envelope, _connector(), chat_repo, agent_name=seeded_agent)
    assert session.title == "DM: Bob"


# ── AC-6: directory-named session titles (DD-7) ──────────────────────────


async def test_channel_session_titled_from_directory_when_entry_exists(
    chat_repo, dir_repo, seeded_agent
) -> None:
    """A channel session created AFTER its directory entry exists is
    titled with display_name."""
    connector = _connector()
    await dir_repo.upsert(
        connector_id="conn-1",
        kind="channel",
        platform_id="ch-1",
        thread_id=None,
        display_name="general",
        username=None,
    )
    envelope = _envelope(channel_id="ch-1", is_dm=False)
    session = await resolve_session(
        envelope, connector, chat_repo, dir_repo, agent_name=seeded_agent
    )
    assert session.title == "general"


async def test_channel_session_titled_with_raw_id_before_directory_entry_exists(
    chat_repo, dir_repo, seeded_agent
) -> None:
    """Before a directory entry exists, the raw channel id — same as
    today — even when a ``dir_repo`` is passed."""
    connector = _connector()
    envelope = _envelope(channel_id="ch-1", is_dm=False)
    session = await resolve_session(
        envelope, connector, chat_repo, dir_repo, agent_name=seeded_agent
    )
    assert session.title == "ch-1"


async def test_channel_session_title_no_retro_rename_after_creation(
    chat_repo, dir_repo, seeded_agent
) -> None:
    """DD-7's stated trade-off: creation-time only — a directory entry
    that appears AFTER the session already exists does not retroactively
    rename it."""
    connector = _connector()
    envelope = _envelope(channel_id="ch-1", is_dm=False)
    session = await resolve_session(
        envelope, connector, chat_repo, dir_repo, agent_name=seeded_agent
    )
    assert session.title == "ch-1"

    await dir_repo.upsert(
        connector_id="conn-1",
        kind="channel",
        platform_id="ch-1",
        thread_id=None,
        display_name="general",
        username=None,
    )
    reloaded = await chat_repo.get(session.id)
    assert reloaded.title == "ch-1"


async def test_dm_session_title_unaffected_by_directory(chat_repo, dir_repo, seeded_agent) -> None:
    """DM titles are unchanged even with a ``dir_repo`` passed and a
    matching directory entry present under a different kind."""
    connector = _connector()
    await dir_repo.upsert(
        connector_id="conn-1",
        kind="channel",
        platform_id="dm-bob",
        thread_id=None,
        display_name="should-not-be-used",
        username=None,
    )
    envelope = _envelope(is_dm=True, peer_name="Bob", channel_id="dm-bob")
    session = await resolve_session(
        envelope, connector, chat_repo, dir_repo, agent_name=seeded_agent
    )
    assert session.title == "DM: Bob"


async def test_resolve_session_reuses_row_within_window(chat_repo, seeded_agent) -> None:
    envelope = _envelope()
    connector = _connector()

    first = await resolve_session(envelope, connector, chat_repo, agent_name=seeded_agent)
    second = await resolve_session(envelope, connector, chat_repo, agent_name=seeded_agent)

    assert second.id == first.id
    assert len(await chat_repo.list()) == 1


async def test_resolve_session_creates_new_row_outside_window(chat_repo, seeded_agent) -> None:
    envelope = _envelope()
    connector = _connector(session_continuation_seconds=1)

    stale_iso = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    stale = ChatSession(
        id="stale-1",
        agent_name=seeded_agent,
        title="stale-title",
        platform="stub",
        connector_id="conn-1",
        channel_id="ch-1",
        thread_id=None,
        peer_id="peer-1",
        last_inbound_at=stale_iso,
        created_at=stale_iso,
        updated_at=stale_iso,
    )
    await chat_repo.create(stale)

    fresh = await resolve_session(envelope, connector, chat_repo, agent_name=seeded_agent)

    assert fresh.id != "stale-1"
    old = await chat_repo.get("stale-1")
    assert old.title == "stale-title"
    assert len(await chat_repo.list()) == 2


async def test_resolve_session_per_thread_distinct(chat_repo, seeded_agent) -> None:
    connector = _connector()
    s_a = await resolve_session(
        _envelope(thread_id="A"), connector, chat_repo, agent_name=seeded_agent
    )
    s_b = await resolve_session(
        _envelope(thread_id="B"), connector, chat_repo, agent_name=seeded_agent
    )
    assert s_a.id != s_b.id


async def test_resolve_session_peer_id_stored_but_not_in_lookup(chat_repo, seeded_agent) -> None:
    connector = _connector()
    s1 = await resolve_session(
        _envelope(peer_id="peer-A"), connector, chat_repo, agent_name=seeded_agent
    )
    s2 = await resolve_session(
        _envelope(peer_id="peer-B"), connector, chat_repo, agent_name=seeded_agent
    )
    assert s2.id == s1.id
    loaded = await chat_repo.get(s1.id)
    assert loaded.peer_id == "peer-A"


async def test_resolve_session_skips_reuse_when_ended_at_is_set(chat_repo, seeded_agent) -> None:
    envelope = _envelope()
    connector = _connector(session_continuation_seconds=86400)

    recent_iso = datetime.now(timezone.utc).isoformat()
    ended = ChatSession(
        id="ended-1",
        agent_name=seeded_agent,
        title="prior",
        platform="stub",
        connector_id="conn-1",
        channel_id="ch-1",
        thread_id=None,
        peer_id="peer-1",
        last_inbound_at=recent_iso,
        created_at=recent_iso,
        updated_at=recent_iso,
        session_metadata={"ended_at": recent_iso},
    )
    await chat_repo.create(ended)

    fresh = await resolve_session(envelope, connector, chat_repo, agent_name=seeded_agent)
    assert fresh.id != "ended-1"
    assert len(await chat_repo.list()) == 2


# ── /new interception ──────────────────────────────────────────────────


async def test_new_ends_session_next_inbound_gets_fresh_row(
    chat_repo, conn_repo, seeded_agent
) -> None:
    connector = _connector()
    await conn_repo.create(connector)
    await _own(conn_repo, channels=["ch-1"])

    original = await resolve_session(_envelope(), connector, chat_repo, agent_name=seeded_agent)

    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager()
    await dispatch_inbound("conn-1", _envelope(text="/new"), manager=mgr)

    reloaded = await chat_repo.get(original.id)
    assert "ended_at" in (reloaded.session_metadata or {})

    fresh = await resolve_session(_envelope(), connector, chat_repo, agent_name=seeded_agent)
    assert fresh.id != original.id


async def test_new_from_an_unowned_channel_is_silent(chat_repo, conn_repo, seeded_agent) -> None:
    """Resolution runs FIRST (DD4): an unowned target drops before ``/new``, so the
    command ends nothing."""
    connector = _connector()
    await conn_repo.create(connector)
    await conn_repo.conn.commit()
    await ConnectorEntryRepository(conn_repo.conn).add_channel("conn-1", "ch-1", None)
    original = await resolve_session(_envelope(), connector, chat_repo, agent_name=seeded_agent)
    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager()

    await dispatch_inbound("conn-1", _envelope(text="/new"), manager=mgr)
    assert "ended_at" not in ((await chat_repo.get(original.id)).session_metadata or {})
    await dispatch_inbound("conn-1", _envelope(text="/new", channel_id="nowhere"), manager=mgr)
    assert len(await chat_repo.list()) == 1


async def test_new_ends_only_the_routed_agents_chat(chat_repo, conn_repo) -> None:
    """DD5: ``/new`` looks the chat up with the routed agent, so a leftover chat of another
    agent on the same key is not ended."""
    connector = _connector()
    await conn_repo.create(connector)
    await SQLiteAgentStore(conn_repo.conn).save(AgentConfig(name="old"))
    await SQLiteAgentStore(conn_repo.conn).save(AgentConfig(name="bot"))
    await _own(conn_repo, channels=["ch-1"], agent="bot")
    old = await resolve_session(_envelope(), connector, chat_repo, agent_name="old")
    mine = await resolve_session(_envelope(), connector, chat_repo, agent_name="bot")
    assert old.id != mine.id

    registry.register_for_test("stub", StubPlugin())
    await dispatch_inbound("conn-1", _envelope(text="/new"), manager=ConnectorManager())

    assert "ended_at" in ((await chat_repo.get(mine.id)).session_metadata or {})
    assert "ended_at" not in ((await chat_repo.get(old.id)).session_metadata or {})


# ── AC-4: directory peer-hook placement (DD-4) ───────────────────────────


async def test_admitted_peer_new_message_records_directory_entry(conn_repo, dir_repo) -> None:
    """An admitted peer's ``/new`` message is still directory-recorded —
    the hook runs BEFORE the ``/new`` early return."""
    connector = _connector()
    await conn_repo.create(connector)
    await _own(conn_repo, peers=["peer-1"])
    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager()

    await dispatch_inbound(
        "conn-1",
        _envelope(peer_id="peer-1", peer_name="Alice", text="/new", is_dm=True),
        manager=mgr,
    )

    entry = await dir_repo.get("conn-1", "peer", "peer-1")
    assert entry is not None
    assert entry.display_name == "Alice"


async def test_admitted_peer_non_replying_channel_records_directory_entry(
    conn_repo, dir_repo
) -> None:
    """An admitted peer's message in a channel the reply policy ignores
    (paired peer, no mention, not always-listen) is still recorded — the
    hook runs BEFORE the ``should_reply`` early return."""
    connector = _connector()
    await conn_repo.create(connector)
    await _own(conn_repo, peers=["peer-1"], channels=["ch-1"], always_listen=False)
    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager()

    envelope = _envelope(
        peer_id="peer-1", peer_name="Alice", is_dm=False, mentions_bot=False, channel_id="ch-1"
    )
    assert should_reply(envelope, False) is False  # sanity: this IS the ignored-reply case

    await dispatch_inbound("conn-1", envelope, manager=mgr)

    entry = await dir_repo.get("conn-1", "peer", "peer-1")
    assert entry is not None
    assert entry.display_name == "Alice"


async def test_a_strangers_dm_records_nothing_in_directory(conn_repo, dir_repo, chat_repo) -> None:
    """DD4's silence guarantee: a peer with no row (a stranger) causes nothing — no chat, no
    directory row — in a DM or in a channel somebody owns."""
    connector = _connector()
    await conn_repo.create(connector)
    await _own(conn_repo, channels=["ch-1"])
    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager()

    await dispatch_inbound(
        "conn-1",
        _envelope(peer_id="unknown-peer", peer_name="Mallory", is_dm=True, channel_id="dm-x"),
        manager=mgr,
    )
    await dispatch_inbound(
        "conn-1",
        _envelope(peer_id="unknown-peer", peer_name="Mallory", is_dm=False, channel_id="ch-9"),
        manager=mgr,
    )

    assert await dir_repo.get("conn-1", "peer", "unknown-peer") is None
    assert await chat_repo.list() == []


async def test_a_peer_with_an_unowned_row_is_recorded_but_not_answered(
    conn_repo, dir_repo, chat_repo
) -> None:
    connector = _connector()
    await conn_repo.create(connector)
    await ConnectorEntryRepository(conn_repo.conn).pair_peer("conn-1", "peer-1", None)
    registry.register_for_test("stub", StubPlugin())

    await dispatch_inbound(
        "conn-1",
        _envelope(peer_id="peer-1", peer_name="Alice", is_dm=True, channel_id="dm-1"),
        manager=ConnectorManager(),
    )

    entry = await dir_repo.get("conn-1", "peer", "peer-1")
    assert entry is not None and entry.display_name == "Alice"
    assert await chat_repo.list() == []


async def test_directory_peer_upsert_uses_username_when_peer_name_carries_it(
    conn_repo, dir_repo
) -> None:
    """DD-4: the platform-supplied username flows into the directory row
    alongside display_name."""
    connector = _connector()
    await conn_repo.create(connector)
    await _own(conn_repo, peers=["peer-1"])
    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager()

    await dispatch_inbound(
        "conn-1",
        _envelope(peer_id="peer-1", peer_name="Alice", peer_username="alice99", is_dm=True),
        manager=mgr,
    )

    entry = await dir_repo.get("conn-1", "peer", "peer-1")
    assert entry.display_name == "Alice"
    assert entry.username == "alice99"


async def test_directory_upsert_survives_a_later_agent_step_failure(
    conn_repo, chat_repo, dir_repo
) -> None:
    """Edge case: the directory upsert commits independently of the
    later agent dispatch — a subsequent ``agent.step`` failure does not
    roll it back (observation is observation)."""
    connector = _connector()
    await conn_repo.create(connector)
    await _own(conn_repo, peers=["peer-1"])
    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager()

    provider_repo = LLMProviderRepository(conn_repo.conn, conn_repo.encryptor)
    await provider_repo.create(
        LLMProviderConfig(id="prov-1", name="p", type="ollama", base_url="http://x")
    )
    agent_store = SQLiteAgentStore(conn_repo.conn)
    await agent_store.save(AgentConfig(name="bot", provider_config_id="prov-1"))

    class RaisingLLM(FakeLLM):
        async def complete(self, *args, **kwargs):
            raise RuntimeError("simulated agent.step failure")

    fake_llm = RaisingLLM(responses=[])

    with patch("the_one.agent.factory.get_provider", lambda name, **kw: fake_llm):
        set_factory(AgentFactory(store=agent_store))
        await dispatch_inbound(
            "conn-1",
            _envelope(peer_id="peer-1", peer_name="Alice", is_dm=True, text="hello"),
            manager=mgr,
        )

    entry = await dir_repo.get("conn-1", "peer", "peer-1")
    assert entry is not None
    assert entry.display_name == "Alice"


async def test_connector_session_system_message_carries_enabled_rules(
    conn_repo, chat_repo, frozen_clock
) -> None:
    """M27 F1 (AC20, connector half): a real ``AgentFactory`` builds the
    connector agent; the persisted session's system message (element 0) is
    base + persona + the agent's enabled rules in order, no disabled rule."""
    from the_one.agent.config import compose_system_prompt

    connector = _connector()
    await conn_repo.create(connector)
    await _own(conn_repo, peers=["peer-1"])
    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager()

    provider_repo = LLMProviderRepository(conn_repo.conn, conn_repo.encryptor)
    await provider_repo.create(
        LLMProviderConfig(id="prov-1", name="p", type="ollama", base_url="http://x")
    )
    agent_store = SQLiteAgentStore(conn_repo.conn)
    await agent_store.save(
        AgentConfig(name="bot", provider_config_id="prov-1", system_prompt="Be brief.")
    )
    rules = AgentRuleRepository(conn_repo.conn)
    await rules.create("bot", "Rule A.")
    await rules.create("bot", "Rule hidden.", enabled=False)
    await rules.create("bot", "Rule B.")

    fake_llm = FakeLLM(responses=[Message.assistant(content="ok")])
    with patch("the_one.agent.factory.get_provider", lambda name, **kw: fake_llm):
        set_factory(AgentFactory(store=agent_store))
        await dispatch_inbound(
            "conn-1",
            _envelope(peer_id="peer-1", peer_name="Alice", is_dm=True, text="hello"),
            manager=mgr,
        )

    sessions = await chat_repo.list()
    assert len(sessions) == 1
    stored = await chat_repo.get(sessions[0].id)
    system = decode_messages(stored.messages)[0]
    from conftest import expected_date_layer

    expected = compose_system_prompt(
        render_platform(Capabilities(knowledge=False)),
        "Be brief.",
        rules=["Rule A.", "Rule B."],
        date_line=expected_date_layer(True),
    )
    assert system.role == Role.SYSTEM
    assert system.content == expected
    assert "Rule hidden." not in system.content


# ── pairing, end to end through dispatch_inbound ─────────────────────────


async def _peers(conn_repo) -> list[tuple[str, str | None]]:
    return [
        (p["peer_id"], p["agent"])
        for p in await ConnectorEntryRepository(conn_repo.conn).list_peers("conn-1")
    ]


async def test_pairing_correct_code_creates_the_peer_row_and_consumes(conn_repo, dir_repo) -> None:
    connector = _connector()
    await conn_repo.create(connector)
    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager()
    code = mgr.generate_pairing_code("conn-1")

    await dispatch_inbound(
        "conn-1",
        _envelope(is_dm=True, text=code, peer_id="peer-1", peer_name="Alice"),
        manager=mgr,
    )

    assert await _peers(conn_repo) == [("peer-1", None)]  # paired with no agent
    # the sender's name is recorded at pairing
    assert (await dir_repo.get("conn-1", "peer", "peer-1")).display_name == "Alice"
    # Consumed — a second use by a DIFFERENT unlisted peer is silent.
    await dispatch_inbound(
        "conn-1", _envelope(is_dm=True, text=code, peer_id="peer-2"), manager=mgr
    )
    assert await _peers(conn_repo) == [("peer-1", None)]
    assert await dir_repo.get("conn-1", "peer", "peer-2") is None


async def test_pairing_code_made_for_an_agent_switches_the_peer_on_for_it(conn_repo) -> None:
    await conn_repo.create(_connector())
    await SQLiteAgentStore(conn_repo.conn).save(AgentConfig(name="bot"))
    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager()
    code = mgr.generate_pairing_code("conn-1", "bot")

    await dispatch_inbound("conn-1", _envelope(is_dm=True, text=code), manager=mgr)

    assert await _peers(conn_repo) == [("peer-1", "bot")]


async def test_pairing_code_for_an_agent_deleted_since_leaves_the_peer_unowned(conn_repo) -> None:
    """DD6: the stored agent is re-checked at consumption; never an FK error."""
    await conn_repo.create(_connector())
    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager()
    code = mgr.generate_pairing_code("conn-1", "gone-agent")

    await dispatch_inbound("conn-1", _envelope(is_dm=True, text=code), manager=mgr)

    assert await _peers(conn_repo) == [("peer-1", None)]


async def test_repairing_never_takes_over_but_fills_an_empty_owner(conn_repo) -> None:
    await conn_repo.create(_connector())
    store = SQLiteAgentStore(conn_repo.conn)
    await store.save(AgentConfig(name="bot"))
    await store.save(AgentConfig(name="other"))
    entries = ConnectorEntryRepository(conn_repo.conn)
    await entries.pair_peer("conn-1", "owned", "bot")
    await entries.pair_peer("conn-1", "empty", None)
    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager()

    # an owned peer's DM is routed to its agent, never read as a code
    assert await entries.pair_peer("conn-1", "owned", "other") == "unchanged"
    # an unowned peer sending the live code gets the code's agent
    code = mgr.generate_pairing_code("conn-1", "other")
    await dispatch_inbound("conn-1", _envelope(is_dm=True, text=code, peer_id="empty"), manager=mgr)

    assert sorted(await _peers(conn_repo)) == [("empty", "other"), ("owned", "bot")]


async def test_pairing_wrong_code_persists_nothing(conn_repo) -> None:
    connector = _connector()
    await conn_repo.create(connector)
    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager()
    mgr.generate_pairing_code("conn-1")

    await dispatch_inbound(
        "conn-1", _envelope(is_dm=True, text="wrong-code", peer_id="peer-1"), manager=mgr
    )
    assert await _peers(conn_repo) == []


async def test_pairing_code_in_a_channel_pairs_nobody(conn_repo) -> None:
    await conn_repo.create(_connector())
    await _own(conn_repo, channels=["ch-1"])
    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager()
    code = mgr.generate_pairing_code("conn-1")

    await dispatch_inbound(
        "conn-1", _envelope(is_dm=False, text=code, mentions_bot=False, peer_id="p9"), manager=mgr
    )
    assert await _peers(conn_repo) == []


async def test_pairing_expired_code_persists_nothing(conn_repo, monkeypatch) -> None:
    import time as time_mod

    connector = _connector()
    await conn_repo.create(connector)
    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager()
    code = mgr.generate_pairing_code("conn-1")

    real_now = time_mod.monotonic()
    monkeypatch.setattr(time_mod, "monotonic", lambda: real_now + 700)
    await dispatch_inbound(
        "conn-1", _envelope(is_dm=True, text=code, peer_id="peer-1"), manager=mgr
    )
    assert await _peers(conn_repo) == []


# ── concurrency: session_locks serialize inbound vs. a concurrent write ──


async def test_dispatch_inbound_serializes_via_session_locks(
    conn_repo, chat_repo, seeded_agent
) -> None:
    connector = _connector()
    await conn_repo.create(connector)
    await _own(conn_repo, channels=["ch-1"], always_listen=False)
    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager()

    envelope = _envelope(channel_id="ch-1", mentions_bot=True)
    # Pre-create the session row so the test knows its id in advance.
    session_row = await resolve_session(envelope, connector, chat_repo, agent_name="bot")

    order: list[str] = []
    started = asyncio.Event()
    release = asyncio.Event()

    class SlowLLM(FakeLLM):
        async def complete(self, *args, **kwargs):
            order.append("dispatch-in-lock")
            started.set()
            await release.wait()
            return await super().complete(*args, **kwargs)

    fake_llm = SlowLLM(responses=[Message.assistant(content="ok")])

    async def _operator_write() -> None:
        await started.wait()
        async with session_locks[session_row.id]:
            order.append("operator-acquired")

    with patch("the_one.agent.factory.get_provider", lambda name, **kw: fake_llm):
        provider_repo = LLMProviderRepository(conn_repo.conn, conn_repo.encryptor)
        await provider_repo.create(
            LLMProviderConfig(id="prov-1", name="p", type="ollama", base_url="http://x")
        )
        agent_store = SQLiteAgentStore(conn_repo.conn)
        cfg = AgentConfig(name="bot", provider_config_id="prov-1")
        await agent_store.save(cfg)
        set_factory(AgentFactory(store=agent_store))

        dispatch_task = asyncio.create_task(dispatch_inbound("conn-1", envelope, manager=mgr))
        operator_task = asyncio.create_task(_operator_write())

        await started.wait()
        await asyncio.sleep(0.05)
        assert "operator-acquired" not in order  # blocked behind the held lock

        release.set()
        await asyncio.gather(dispatch_task, operator_task)

    assert order == ["dispatch-in-lock", "operator-acquired"]


# ── full stub round trip (acceptance criterion #1) ───────────────────────


async def test_round_trip_paired_peer_gets_reply(conn_repo, chat_repo) -> None:
    """Also the DD-10 skip-rule proof: this turn's successful
    ``send_to_platform_channel`` result must suppress ``_auto_deliver_reply``
    for the turn's trailing plain-text message (``done``) — exactly one
    outbound record (the tool's own), and ``done`` stays operator-only."""
    connector = _connector()
    await conn_repo.create(connector)
    await _own(conn_repo, peers=["peer-1"])
    registry.register_for_test("stub", StubPlugin())

    provider_repo = LLMProviderRepository(conn_repo.conn, conn_repo.encryptor)
    await provider_repo.create(
        LLMProviderConfig(id="prov-1", name="p", type="ollama", base_url="http://x")
    )
    agent_store = SQLiteAgentStore(conn_repo.conn)
    await agent_store.save(AgentConfig(name="bot", provider_config_id="prov-1"))

    reply = Message.assistant(
        content="",
        tool_calls=[
            ToolCall(
                id="tc1",
                name="send_to_platform_channel",
                arguments={
                    "target": {"connector_id": "conn-1", "peer_id": "peer-1"},
                    "content": "hi back",
                },
            )
        ],
    )
    done = Message.assistant(content="done")
    fake_llm = FakeLLM(responses=[reply, done])

    with patch("the_one.agent.factory.get_provider", lambda name, **kw: fake_llm):
        set_factory(AgentFactory(store=agent_store))
        mgr = ConnectorManager(poll_interval=0.01)
        set_manager(mgr)
        encryptor = get_encryptor(settings.data_dir)
        mgr.start(connector, encryptor)
        await asyncio.sleep(0.05)

        envelope = _envelope(is_dm=True, peer_id="peer-1", channel_id="dm-peer-1")
        await StubPlugin.push_inbound("conn-1", envelope)

        await mgr.drain()

    assert len(StubPlugin.outbound_records) == 1
    target, content = StubPlugin.outbound_records[0]
    assert content == "hi back"
    assert target.peer_id == "peer-1"

    sessions = await chat_repo.list()
    persisted = decode_messages(sessions[0].messages)
    assistant_messages = [m for m in persisted if m.role == Role.ASSISTANT]
    assert [m.content for m in assistant_messages][-1] == "done"
    # DD-10 skip rule: the turn already tool-sent successfully, so the
    # trailing plain-text "done" is NOT separately auto-delivered — it
    # stays operator-only, and outbound gained no second record for it.
    assert assistant_messages[-1].visibility == OPERATOR_VISIBILITY


async def test_round_trip_cross_channel_tool_send_suppresses_auto_reply(
    conn_repo, chat_repo
) -> None:
    """DD-10's accepted trade-off: the skip rule is a whole-turn scan, not
    scoped to the originating target — a successful ``send_to_platform_channel``
    result anywhere in the turn suppresses auto-delivery, even when that
    tool-send targeted a DIFFERENT channel than the one the inbound message
    came in on. The originating channel (``ch-1``) gets no auto-delivered
    reply; outbound gains only the tool's own record (to ``ch-2``); the
    turn's trailing plain-text ``done`` stays operator-only."""
    connector = _connector()
    await conn_repo.create(connector)
    await _own(conn_repo, channels=["ch-1", "ch-2"], always_listen=False)
    registry.register_for_test("stub", StubPlugin())

    provider_repo = LLMProviderRepository(conn_repo.conn, conn_repo.encryptor)
    await provider_repo.create(
        LLMProviderConfig(id="prov-1", name="p", type="ollama", base_url="http://x")
    )
    agent_store = SQLiteAgentStore(conn_repo.conn)
    await agent_store.save(AgentConfig(name="bot", provider_config_id="prov-1"))

    reply = Message.assistant(
        content="",
        tool_calls=[
            ToolCall(
                id="tc1",
                name="send_to_platform_channel",
                arguments={
                    "target": {"connector_id": "conn-1", "channel_id": "ch-2"},
                    "content": "posted elsewhere",
                },
            )
        ],
    )
    done = Message.assistant(content="done")
    fake_llm = FakeLLM(responses=[reply, done])

    with patch("the_one.agent.factory.get_provider", lambda name, **kw: fake_llm):
        set_factory(AgentFactory(store=agent_store))
        mgr = ConnectorManager(poll_interval=0.01)
        set_manager(mgr)
        encryptor = get_encryptor(settings.data_dir)
        mgr.start(connector, encryptor)
        await asyncio.sleep(0.05)

        # Inbound arrives on ch-1 — the tool-send above targets ch-2.
        envelope = _envelope(channel_id="ch-1", mentions_bot=True)
        await StubPlugin.push_inbound("conn-1", envelope)

        await mgr.drain()

    # Only the tool's own send lands — to ch-2, never an auto-delivery to
    # the originating ch-1.
    assert len(StubPlugin.outbound_records) == 1
    target, content = StubPlugin.outbound_records[0]
    assert content == "posted elsewhere"
    assert target.channel_id == "ch-2"

    sessions = await chat_repo.list()
    persisted = decode_messages(sessions[0].messages)
    assistant_messages = [m for m in persisted if m.role == Role.ASSISTANT]
    assert [m.content for m in assistant_messages][-1] == "done"
    # DD-10 skip rule applies turn-wide, not per-target: the trailing
    # plain-text "done" stays operator-only even though the tool-send that
    # triggered the skip went to a different channel than ch-1.
    assert assistant_messages[-1].visibility == OPERATOR_VISIBILITY


async def test_round_trip_peer_message_persists_attribution(conn_repo, chat_repo) -> None:
    """M23 F02 L03 (behavior-test fix): the persisted USER message from a
    peer's inbound DM carries ``peer_name`` — the Chat UI's ``msg-from-peer``
    / visually-hidden ``From {peer}: `` attribution rendering (pinned
    against SEEDED data by
    ``tests/browser/test_flow_chat_peer_attribution.py``) depends on this
    field being set by the LIVE dispatch pipeline, not just by hand-built
    fixtures. Regression test for behavior-test run
    ``2026-08-31-21-37-14`` checkpoint 5: ``dispatch_inbound`` persisted
    inbound messages with ``peer_name=None``, so the seeded-data browser
    test passed while the real pipeline's output could not render
    attribution at all.
    """
    connector = _connector()
    await conn_repo.create(connector)
    await _own(conn_repo, peers=["peer-1"])
    registry.register_for_test("stub", StubPlugin())

    provider_repo = LLMProviderRepository(conn_repo.conn, conn_repo.encryptor)
    await provider_repo.create(
        LLMProviderConfig(id="prov-1", name="p", type="ollama", base_url="http://x")
    )
    agent_store = SQLiteAgentStore(conn_repo.conn)
    await agent_store.save(AgentConfig(name="bot", provider_config_id="prov-1"))
    fake_llm = FakeLLM(responses=[Message.assistant(content="hi there")])

    with patch("the_one.agent.factory.get_provider", lambda name, **kw: fake_llm):
        set_factory(AgentFactory(store=agent_store))
        mgr = ConnectorManager()
        envelope = _envelope(
            is_dm=True,
            peer_id="peer-1",
            peer_name="Alice",
            channel_id="dm-peer-1",
            text="hello?",
        )
        await dispatch_inbound("conn-1", envelope, manager=mgr)

    sessions = await chat_repo.list()
    assert len(sessions) == 1
    persisted = decode_messages(sessions[0].messages)
    user_messages = [m for m in persisted if m.role == Role.USER]
    assert len(user_messages) == 1
    assert user_messages[0].content == "hello?"
    assert user_messages[0].peer_name == "Alice"
    # bind_peer_name touches ONLY messages[pre_step_len] (Role.USER) — the
    # assistant reply must be left alone (disjoint from tag_post_step_visibility's
    # own Role.USER-skipping contract).
    assistant_messages = [m for m in persisted if m.role == Role.ASSISTANT]
    assert assistant_messages and all(m.peer_name is None for m in assistant_messages)


async def test_round_trip_unknown_peer_no_reply_nothing_persisted(conn_repo, chat_repo) -> None:
    connector = _connector()
    await conn_repo.create(connector)
    await _own(conn_repo, peers=["someone-else"])
    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager(poll_interval=0.01)
    set_manager(mgr)
    encryptor = get_encryptor(settings.data_dir)
    mgr.start(connector, encryptor)
    await asyncio.sleep(0.05)

    envelope = _envelope(peer_id="unknown-peer", channel_id="unknown-ch")
    await StubPlugin.push_inbound("conn-1", envelope)

    await mgr.drain()

    assert StubPlugin.outbound_records == []
    assert await chat_repo.list() == []


async def test_unknown_command_reaches_agent_as_text(conn_repo) -> None:
    """``/foo`` (not ``/new``) is not intercepted — the agent sees it."""
    connector = _connector()
    await conn_repo.create(connector)
    await _own(conn_repo, channels=["ch-1"], always_listen=False)
    registry.register_for_test("stub", StubPlugin())

    provider_repo = LLMProviderRepository(conn_repo.conn, conn_repo.encryptor)
    await provider_repo.create(
        LLMProviderConfig(id="prov-1", name="p", type="ollama", base_url="http://x")
    )
    agent_store = SQLiteAgentStore(conn_repo.conn)
    await agent_store.save(AgentConfig(name="bot", provider_config_id="prov-1"))
    fake_llm = FakeLLM(responses=[Message.assistant(content="ok")])

    with patch("the_one.agent.factory.get_provider", lambda name, **kw: fake_llm):
        set_factory(AgentFactory(store=agent_store))
        mgr = ConnectorManager()
        envelope = _envelope(channel_id="ch-1", mentions_bot=True, text="/foo bar baz")
        await dispatch_inbound("conn-1", envelope, manager=mgr)

    assert len(fake_llm.calls) == 1
    # ``fake_llm.calls[0]["messages"]`` is a reference to ``agent.messages``,
    # which ``agent.step`` keeps mutating after the call — so the LAST
    # element by the time we inspect it is the assistant reply, not the
    # user turn that triggered it. Filter for the user message instead.
    user_messages = [m for m in fake_llm.calls[0]["messages"] if m.role == Role.USER]
    assert user_messages[-1].content == "/foo bar baz"


# ── DD-10: auto-reply mechanical fallback ────────────────────────────────


async def _seed_provider_and_agent(conn_repo, agent_store) -> None:
    provider_repo = LLMProviderRepository(conn_repo.conn, conn_repo.encryptor)
    await provider_repo.create(
        LLMProviderConfig(id="prov-1", name="p", type="ollama", base_url="http://x")
    )
    await agent_store.save(AgentConfig(name="bot", provider_config_id="prov-1"))


async def test_auto_reply_delivers_plain_text_channel_target_with_thread_id(
    conn_repo, chat_repo
) -> None:
    """(a) A plain-text reply on a channel turn auto-delivers via the stub
    plugin's live client — the outbound record carries a ``ChannelTarget``
    with the envelope's own ``channel_id``/``thread_id``, and the persisted
    assistant message is peer-visible."""
    connector = _connector()
    await conn_repo.create(connector)
    await _own(conn_repo, channels=["ch-1"], always_listen=True)
    registry.register_for_test("stub", StubPlugin())
    agent_store = SQLiteAgentStore(conn_repo.conn)
    await _seed_provider_and_agent(conn_repo, agent_store)
    fake_llm = FakeLLM(responses=[Message.assistant(content="the answer is 4")])

    with patch("the_one.agent.factory.get_provider", lambda name, **kw: fake_llm):
        set_factory(AgentFactory(store=agent_store))
        mgr = ConnectorManager(poll_interval=0.01)
        set_manager(mgr)
        encryptor = get_encryptor(settings.data_dir)
        mgr.start(connector, encryptor)
        await asyncio.sleep(0.05)

        envelope = _envelope(
            channel_id="ch-1",
            thread_id="thread-9",
            is_dm=False,
            mentions_bot=False,
            text="what is 2+2?",
        )
        await StubPlugin.push_inbound("conn-1", envelope)
        await mgr.drain()

    assert len(StubPlugin.outbound_records) == 1
    target, content = StubPlugin.outbound_records[0]
    assert content == "the answer is 4"
    assert isinstance(target, ChannelTarget)
    assert target.connector_id == "conn-1"
    assert target.channel_id == "ch-1"
    assert target.thread_id == "thread-9"

    sessions = await chat_repo.list()
    assert len(sessions) == 1
    persisted = decode_messages(sessions[0].messages)
    assistant_messages = [m for m in persisted if m.role == Role.ASSISTANT]
    assert len(assistant_messages) == 1
    assert assistant_messages[0].content == "the answer is 4"
    assert assistant_messages[0].visibility is None


async def test_auto_reply_delivers_plain_text_dm_peer_target(conn_repo, chat_repo) -> None:
    """(b) A DM envelope resolves a ``PeerTarget`` (not ``ChannelTarget``)."""
    connector = _connector()
    await conn_repo.create(connector)
    await _own(conn_repo, peers=["peer-1"])
    registry.register_for_test("stub", StubPlugin())
    agent_store = SQLiteAgentStore(conn_repo.conn)
    await _seed_provider_and_agent(conn_repo, agent_store)
    fake_llm = FakeLLM(responses=[Message.assistant(content="hi there")])

    with patch("the_one.agent.factory.get_provider", lambda name, **kw: fake_llm):
        set_factory(AgentFactory(store=agent_store))
        mgr = ConnectorManager(poll_interval=0.01)
        set_manager(mgr)
        encryptor = get_encryptor(settings.data_dir)
        mgr.start(connector, encryptor)
        await asyncio.sleep(0.05)

        envelope = _envelope(is_dm=True, peer_id="peer-1", channel_id="dm-peer-1", text="hello?")
        await StubPlugin.push_inbound("conn-1", envelope)
        await mgr.drain()

    assert len(StubPlugin.outbound_records) == 1
    target, content = StubPlugin.outbound_records[0]
    assert content == "hi there"
    assert isinstance(target, PeerTarget)
    assert target.connector_id == "conn-1"
    assert target.peer_id == "peer-1"

    sessions = await chat_repo.list()
    persisted = decode_messages(sessions[0].messages)
    assistant_messages = [m for m in persisted if m.role == Role.ASSISTANT]
    assert assistant_messages[0].visibility is None


async def test_auto_reply_no_live_client_stays_operator_only_no_raise(conn_repo, chat_repo) -> None:
    """(d) Delivery failure — no live client registered for the connector
    (``manager.client_for`` returns ``None``) — logs and leaves the text
    operator-only; ``dispatch_inbound`` does not raise, and the turn is
    still persisted."""
    connector = _connector()
    await conn_repo.create(connector)
    await _own(conn_repo, peers=["peer-1"])
    registry.register_for_test("stub", StubPlugin())
    agent_store = SQLiteAgentStore(conn_repo.conn)
    await _seed_provider_and_agent(conn_repo, agent_store)
    fake_llm = FakeLLM(responses=[Message.assistant(content="hi there")])

    with patch("the_one.agent.factory.get_provider", lambda name, **kw: fake_llm):
        set_factory(AgentFactory(store=agent_store))
        mgr = ConnectorManager()  # never started — client_for("conn-1") is None
        envelope = _envelope(is_dm=True, peer_id="peer-1", channel_id="dm-peer-1", text="hello?")
        await dispatch_inbound("conn-1", envelope, manager=mgr)  # must not raise

    assert StubPlugin.outbound_records == []
    sessions = await chat_repo.list()
    assert len(sessions) == 1
    persisted = decode_messages(sessions[0].messages)
    assistant_messages = [m for m in persisted if m.role == Role.ASSISTANT]
    assert assistant_messages[0].content == "hi there"
    assert assistant_messages[0].visibility == OPERATOR_VISIBILITY


async def test_auto_reply_send_raises_connector_client_error_stays_operator_only(
    conn_repo, chat_repo
) -> None:
    """(d) Delivery failure — a live client whose ``send()`` raises
    ``ConnectorClientError`` — also logs and leaves the text operator-only,
    with no raise and the turn still persisted."""
    connector = _connector()
    await conn_repo.create(connector)
    await _own(conn_repo, peers=["peer-1"])
    registry.register_for_test("stub", StubPlugin())
    StubPlugin.send_should_raise = ConnectorClientError("platform unreachable")
    agent_store = SQLiteAgentStore(conn_repo.conn)
    await _seed_provider_and_agent(conn_repo, agent_store)
    fake_llm = FakeLLM(responses=[Message.assistant(content="hi there")])

    with patch("the_one.agent.factory.get_provider", lambda name, **kw: fake_llm):
        set_factory(AgentFactory(store=agent_store))
        mgr = ConnectorManager(poll_interval=0.01)
        set_manager(mgr)
        encryptor = get_encryptor(settings.data_dir)
        mgr.start(connector, encryptor)
        await asyncio.sleep(0.05)

        envelope = _envelope(is_dm=True, peer_id="peer-1", channel_id="dm-peer-1", text="hello?")
        await StubPlugin.push_inbound("conn-1", envelope)
        await mgr.drain()  # must not raise

    assert StubPlugin.outbound_records == []
    sessions = await chat_repo.list()
    assert len(sessions) == 1
    persisted = decode_messages(sessions[0].messages)
    assistant_messages = [m for m in persisted if m.role == Role.ASSISTANT]
    assert assistant_messages[0].content == "hi there"
    assert assistant_messages[0].visibility == OPERATOR_VISIBILITY


async def test_silence_paths_never_auto_deliver(conn_repo, chat_repo) -> None:
    """(e) Unadmitted sender, ``should_reply`` false, and ``/new`` all
    short-circuit ``dispatch_inbound`` before ``agent.step`` ever runs —
    no possible auto-delivery, and nothing outbound or persisted."""
    connector = _connector()
    await conn_repo.create(connector)
    # ch-1 is owned but NOT always-listen, and the envelope below sets no mention, so
    # should_reply is False for that channel.
    await _own(conn_repo, peers=["peer-1"], channels=["ch-1"], always_listen=False)
    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager()

    # Unadmitted sender and an unknown channel: silence at admission.
    await dispatch_inbound(
        "conn-1", _envelope(peer_id="unknown-peer", channel_id="unknown-ch"), manager=mgr
    )
    # Owned channel, but should_reply is False (no mention, no always-listen, not a DM).
    await dispatch_inbound(
        "conn-1",
        _envelope(channel_id="ch-1", is_dm=False, mentions_bot=False),
        manager=mgr,
    )
    # ``/new`` is intercepted before should_reply is even consulted, and ends nothing here.
    await dispatch_inbound(
        "conn-1", _envelope(is_dm=True, peer_id="peer-1", text="/new"), manager=mgr
    )

    assert StubPlugin.outbound_records == []
    assert await chat_repo.list() == []


async def test_dispatch_inbound_sets_turn_context_with_the_envelope_peer(
    conn_repo, chat_repo, seeded_agent
) -> None:
    """M27 F2 L2 (AC3): inside a tool during ``dispatch_inbound`` the notes
    ``TurnContext`` carries the envelope's peer and the session row id."""
    from the_one.agent._context import current_turn
    from the_one.agent.core import Agent
    from the_one.tools.base import Tool, ToolRegistry

    connector = _connector()
    await conn_repo.create(connector)
    await _own(conn_repo, peers=["peer-1"])
    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager()

    seen: list = []

    class Probe(Tool):
        name = "probe"
        description = "probe"
        parameters = {"type": "object", "properties": {}, "required": []}

        async def execute(self, **kwargs) -> str:
            seen.append(current_turn.get())
            return "ok"

    class _Factory:
        async def create(self, name: str):
            reg = ToolRegistry()
            reg.register(Probe())
            llm = FakeLLM(
                [
                    Message.assistant(
                        "", tool_calls=[ToolCall(id="c1", name="probe", arguments={})]
                    ),
                    Message.assistant("done"),
                ]
            )
            return Agent(llm=llm, tools=reg, system_prompt="sys")

    set_factory(_Factory())  # type: ignore[arg-type]
    await dispatch_inbound(
        "conn-1",
        _envelope(peer_id="peer-1", peer_name="Alice", is_dm=True, text="hello"),
        manager=mgr,
    )

    assert len(seen) == 1 and seen[0] is not None
    turn = seen[0]
    assert (turn.peer.platform, turn.peer.connector_id) == ("stub", "conn-1")
    assert (turn.peer.peer_id, turn.peer.peer_name) == ("peer-1", "Alice")
    sessions = await chat_repo.list()
    assert turn.session_id == sessions[0].id
    assert current_turn.get() is None


# ── M31 F6 leg 06 (DD8): the step-limit line ─────────────────────────────

_STEP_LIMIT_LINE = "(Stopped: reached its step limit for this message.)"


def _always_tool_call(tool: str = "current_time", args: dict | None = None, n: int = 1) -> list:
    return [
        Message.assistant(
            content="", tool_calls=[ToolCall(id=f"tc{i}", name=tool, arguments=args or {})]
        )
        for i in range(n)
    ]


async def _run_one_turn(conn_repo, responses, *, max_iterations=1, live=True) -> None:
    connector = _connector()
    await conn_repo.create(connector)
    await _own(conn_repo, peers=["peer-1"])
    registry.register_for_test("stub", StubPlugin())
    provider_repo = LLMProviderRepository(conn_repo.conn, conn_repo.encryptor)
    await provider_repo.create(
        LLMProviderConfig(id="prov-1", name="p", type="ollama", base_url="http://x")
    )
    agent_store = SQLiteAgentStore(conn_repo.conn)
    await agent_store.save(
        AgentConfig(name="bot", provider_config_id="prov-1", max_iterations=max_iterations)
    )
    fake_llm = FakeLLM(responses=responses)
    envelope = _envelope(is_dm=True, peer_id="peer-1", channel_id="dm-peer-1", text="go")
    with patch("the_one.agent.factory.get_provider", lambda name, **kw: fake_llm):
        set_factory(AgentFactory(store=agent_store))
        mgr = ConnectorManager(poll_interval=0.01)
        set_manager(mgr)
        if live:
            mgr.start(connector, get_encryptor(settings.data_dir))
            await asyncio.sleep(0.05)
            await StubPlugin.push_inbound("conn-1", envelope)
            await mgr.drain()
        else:
            await dispatch_inbound("conn-1", envelope, manager=mgr)


def _persisted_text(sessions) -> str:
    return " ".join(str(m.content) for m in decode_messages(sessions[0].messages))


async def test_step_limit_line_sent_once_and_not_stored(conn_repo, chat_repo) -> None:
    await _run_one_turn(conn_repo, _always_tool_call())
    assert [c for _, c in StubPlugin.outbound_records] == [_STEP_LIMIT_LINE]
    target, _ = StubPlugin.outbound_records[0]
    assert isinstance(target, PeerTarget) and target.peer_id == "peer-1"
    sessions = await chat_repo.list()
    assert "step limit" not in _persisted_text(sessions)


async def test_step_limit_turn_stores_the_count_on_its_last_message(conn_repo, chat_repo) -> None:
    # Sortie 39 DD2: the web app draws the notice from this record.
    await _run_one_turn(conn_repo, _always_tool_call())
    persisted = decode_messages((await chat_repo.list())[0].messages)
    assert [m.step_limit for m in persisted[:-1]] == [None] * (len(persisted) - 1)
    assert persisted[-1].step_limit == 1
    assert persisted[-1].role == Role.TOOL


async def test_a_normal_connector_turn_stores_no_step_count(conn_repo, chat_repo) -> None:
    await _run_one_turn(conn_repo, [Message.assistant(content="fine")], max_iterations=2)
    persisted = decode_messages((await chat_repo.list())[0].messages)
    assert persisted and all(m.step_limit is None for m in persisted)


async def test_step_limit_line_sent_after_send_to_platform_channel_turn(
    conn_repo, chat_repo
) -> None:
    send = _always_tool_call(
        "send_to_platform_channel",
        {"target": {"connector_id": "conn-1", "peer_id": "peer-1"}, "content": "hi back"},
    )
    await _run_one_turn(conn_repo, send)
    assert [c for _, c in StubPlugin.outbound_records] == ["hi back", _STEP_LIMIT_LINE]


async def test_no_step_limit_line_for_a_normal_turn(conn_repo, chat_repo) -> None:
    await _run_one_turn(conn_repo, [Message.assistant(content="fine")], max_iterations=2)
    assert [c for _, c in StubPlugin.outbound_records] == ["fine"]


async def test_step_limit_line_send_failure_keeps_the_persisted_turn(conn_repo, chat_repo) -> None:
    StubPlugin.send_should_raise = ConnectorClientError("platform unreachable")
    await _run_one_turn(conn_repo, _always_tool_call())  # must not raise
    assert StubPlugin.outbound_records == []
    sessions = await chat_repo.list()
    persisted = decode_messages(sessions[0].messages)
    assert [m.role for m in persisted if m.role == Role.TOOL]  # the turn was stored
    assert "step limit" not in _persisted_text(sessions)


async def test_step_limit_line_with_no_live_client_is_dropped(conn_repo, chat_repo, caplog) -> None:
    with caplog.at_level("WARNING"):
        await _run_one_turn(conn_repo, _always_tool_call(), live=False)
    assert StubPlugin.outbound_records == []
    assert "step-limit line skipped" in caplog.text
    sessions = await chat_repo.list()
    assert len(sessions) == 1


# ── Sortie 30 (DD6): the cut-off line ────────────────────────────────────

_CUT_OFF_LINE = "(Stopped: the reply ran out of room before it finished.)"


def _cut_off_reply(text: str = "partial") -> Message:
    return Message.assistant(content=text, stop_reason="max_tokens")


async def test_cut_off_line_sent_after_the_reply_and_not_stored(conn_repo, chat_repo) -> None:
    await _run_one_turn(conn_repo, [_cut_off_reply()], max_iterations=2)
    assert [c for _, c in StubPlugin.outbound_records] == ["partial", _CUT_OFF_LINE]
    sessions = await chat_repo.list()
    assert "ran out of room" not in _persisted_text(sessions)


async def test_cut_off_line_send_failure_keeps_the_persisted_turn(conn_repo, chat_repo) -> None:
    StubPlugin.send_should_raise = ConnectorClientError("platform unreachable")
    await _run_one_turn(conn_repo, [_cut_off_reply()], max_iterations=2)  # must not raise
    sessions = await chat_repo.list()
    assert "partial" in _persisted_text(sessions)


async def test_no_cut_off_line_for_a_normal_turn(conn_repo, chat_repo) -> None:
    await _run_one_turn(conn_repo, [Message.assistant(content="fine")], max_iterations=2)
    assert [c for _, c in StubPlugin.outbound_records] == ["fine"]


async def test_no_cut_off_line_for_an_errored_turn(conn_repo, chat_repo) -> None:
    class Boom(FakeLLM):
        async def complete(self, *a, **k):
            raise RuntimeError("provider down")

        async def stream(self, *a, **k):
            raise RuntimeError("provider down")
            yield  # pragma: no cover

    connector = _connector()
    await conn_repo.create(connector)
    await _own(conn_repo, peers=["peer-1"])
    registry.register_for_test("stub", StubPlugin())
    await LLMProviderRepository(conn_repo.conn, conn_repo.encryptor).create(
        LLMProviderConfig(id="prov-1", name="p", type="ollama", base_url="http://x")
    )
    store = SQLiteAgentStore(conn_repo.conn)
    await store.save(AgentConfig(name="bot", provider_config_id="prov-1"))
    envelope = _envelope(is_dm=True, peer_id="peer-1", channel_id="dm-peer-1", text="go")
    with patch("the_one.agent.factory.get_provider", lambda name, **kw: Boom(responses=[])):
        set_factory(AgentFactory(store=store))
        mgr = ConnectorManager(poll_interval=0.01)
        set_manager(mgr)
        await dispatch_inbound("conn-1", envelope, manager=mgr)
    assert all(c != _CUT_OFF_LINE for _, c in StubPlugin.outbound_records)


# ── Sortie 23: per-entry routing (DD4, DD5) ──────────────────────────────


async def _two_agents(conn_repo) -> AgentFactory:
    """The connector, a provider and two agents (``bot`` and ``bot2``); a factory for them."""
    await conn_repo.create(_connector())
    await LLMProviderRepository(conn_repo.conn, conn_repo.encryptor).create(
        LLMProviderConfig(id="prov-1", name="p", type="ollama", base_url="http://x")
    )
    store = SQLiteAgentStore(conn_repo.conn)
    for name in ("bot", "bot2"):
        await store.save(AgentConfig(name=name, provider_config_id="prov-1"))
    registry.register_for_test("stub", StubPlugin())
    return AgentFactory(store=store)


async def _send(factory, envelope, replies=1) -> FakeLLM:
    llm = FakeLLM(responses=[Message.assistant(content="ok") for _ in range(replies)])
    with patch("the_one.agent.factory.get_provider", lambda name, **kw: llm):
        set_factory(factory)
        await dispatch_inbound("conn-1", envelope, manager=ConnectorManager())
    return llm


async def test_a_dm_reaches_the_peers_owner_only(conn_repo, chat_repo) -> None:
    factory = await _two_agents(conn_repo)
    entries = ConnectorEntryRepository(conn_repo.conn)
    await entries.pair_peer("conn-1", "peer-1", "bot2")
    await entries.pair_peer("conn-1", "peer-2", "bot")

    llm = await _send(factory, _envelope(is_dm=True, peer_id="peer-1", channel_id="dm-1"))

    assert len(llm.calls) == 1
    assert [s.agent_name for s in await chat_repo.list()] == ["bot2"]


async def test_a_dm_from_an_unowned_or_unknown_peer_is_dropped(conn_repo, chat_repo) -> None:
    factory = await _two_agents(conn_repo)
    await ConnectorEntryRepository(conn_repo.conn).pair_peer("conn-1", "free", None)

    for peer in ("free", "stranger"):
        llm = await _send(factory, _envelope(is_dm=True, peer_id=peer, channel_id=f"dm-{peer}"))
        assert llm.calls == []
    assert await chat_repo.list() == []
    assert await _peers(conn_repo) == [("free", None)]


async def test_a_paired_person_is_not_answered_in_a_channel_nobody_owns(
    conn_repo, chat_repo
) -> None:
    """DD4: peer rows play no part in channel admission (accepted narrowing, DD18 (b))."""
    factory = await _two_agents(conn_repo)
    await ConnectorEntryRepository(conn_repo.conn).pair_peer("conn-1", "peer-1", "bot")
    entries = ConnectorEntryRepository(conn_repo.conn)
    await entries.add_channel("conn-1", "free-room", None)

    for channel in ("free-room", "unlisted-room"):
        llm = await _send(factory, _envelope(channel_id=channel, mentions_bot=True))
        assert llm.calls == []
    assert await chat_repo.list() == []


async def test_a_channel_message_reaches_the_channels_owner_only(conn_repo, chat_repo) -> None:
    factory = await _two_agents(conn_repo)
    await ConnectorEntryRepository(conn_repo.conn).add_channel("conn-1", "ch-1", "bot2")

    llm = await _send(factory, _envelope(channel_id="ch-1", mentions_bot=True))

    assert len(llm.calls) == 1
    assert [s.agent_name for s in await chat_repo.list()] == ["bot2"]


async def test_a_channel_replies_on_a_mention_or_always_listen_only(conn_repo, chat_repo) -> None:
    factory = await _two_agents(conn_repo)
    entries = ConnectorEntryRepository(conn_repo.conn)
    await entries.add_channel("conn-1", "quiet", "bot", always_listen=False)
    await entries.add_channel("conn-1", "loud", "bot", always_listen=True)

    assert (await _send(factory, _envelope(channel_id="quiet"))).calls == []
    assert len((await _send(factory, _envelope(channel_id="quiet", mentions_bot=True))).calls) == 1
    assert len((await _send(factory, _envelope(channel_id="loud"))).calls) == 1


async def test_a_thread_message_routes_as_its_parent_channel_row(conn_repo, chat_repo) -> None:
    """DD3: the Discord plugin emits ``channel_id`` = parent, ``thread_id`` = thread, so the
    parent's row admits it and the chat is keyed (parent, thread)."""
    factory = await _two_agents(conn_repo)
    await ConnectorEntryRepository(conn_repo.conn).add_channel("conn-1", "parent", "bot")

    await _send(factory, _envelope(channel_id="parent", thread_id="th-1"))

    [session] = await chat_repo.list()
    assert (session.channel_id, session.thread_id, session.agent_name) == ("parent", "th-1", "bot")


async def test_a_channel_moved_to_another_agent_starts_that_agents_own_chat(
    conn_repo, chat_repo, monkeypatch
) -> None:
    """DD5: inside the continuation window the new owner does NOT load or save into the old
    owner's chat; the old chat stays under its agent."""
    monkeypatch.setenv("THE_ONE_SESSION_CONTINUATION_SECONDS", "3600")
    factory = await _two_agents(conn_repo)
    entries = ConnectorEntryRepository(conn_repo.conn)
    await entries.add_channel("conn-1", "ch-1", "bot")

    await _send(factory, _envelope(channel_id="ch-1", mentions_bot=True, text="one"))
    [first] = await chat_repo.list()
    assert first.agent_name == "bot"

    await conn_repo.conn.execute(
        "UPDATE connector_channels SET agent_name = 'bot2' WHERE channel_id = 'ch-1'"
    )
    await conn_repo.conn.commit()
    await _send(factory, _envelope(channel_id="ch-1", mentions_bot=True, text="two"))

    sessions = {s.agent_name: s for s in await chat_repo.list()}
    assert set(sessions) == {"bot", "bot2"}
    old = decode_messages((await chat_repo.get(sessions["bot"].id)).messages)
    new = decode_messages((await chat_repo.get(sessions["bot2"].id)).messages)
    assert [m.content for m in old if m.role == Role.USER] == ["one"]
    assert [m.content for m in new if m.role == Role.USER] == ["two"]


# ── Squawk 0459: one INFO line per inbound envelope ──────────────────────

_INBOUND_LOGGER = "the_one.connectors.inbound"


def _outcome_lines(caplog) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.name == _INBOUND_LOGGER and r.levelname == "INFO" and "connector inbound:" in r.message
    ]


@pytest.mark.parametrize(
    ("scenario", "expected"),
    [
        (
            "routed",
            "connector inbound: connector=conn-1 kind=channel channel=ch-1 peer=peer-1 "
            "outcome=routed to bot",
        ),
        (
            "not-mentioned",
            "connector inbound: connector=conn-1 kind=channel channel=ch-1 peer=peer-1 "
            "outcome=not mentioned (no reply)",
        ),
        (
            "new",
            "connector inbound: connector=conn-1 kind=channel channel=ch-1 peer=peer-1 "
            "outcome=/new",
        ),
        (
            "channel-unowned",
            "connector inbound: connector=conn-1 kind=channel channel=nowhere peer=peer-1 "
            "outcome=dropped: no owner",
        ),
        (
            "dm-stranger",
            "connector inbound: connector=conn-1 kind=dm channel=dm-1 peer=peer-9 "
            "outcome=dropped: no owner",
        ),
        (
            "dm-routed",
            "connector inbound: connector=conn-1 kind=dm channel=dm-1 peer=peer-1 "
            "outcome=routed to bot",
        ),
    ],
)
async def test_each_inbound_outcome_logs_one_info_line(
    conn_repo, caplog, scenario, expected
) -> None:
    factory = await _two_agents(conn_repo)
    entries = ConnectorEntryRepository(conn_repo.conn)
    await entries.add_channel("conn-1", "ch-1", "bot", always_listen=False)
    await entries.pair_peer("conn-1", "peer-1", "bot")
    envelopes = {
        "routed": _envelope(mentions_bot=True),
        "not-mentioned": _envelope(),
        "new": _envelope(text="/new"),
        "channel-unowned": _envelope(channel_id="nowhere", mentions_bot=True),
        "dm-stranger": _envelope(is_dm=True, peer_id="peer-9", channel_id="dm-1"),
        "dm-routed": _envelope(is_dm=True, channel_id="dm-1"),
    }

    with caplog.at_level("INFO", logger=_INBOUND_LOGGER):
        await _send(factory, envelopes[scenario])

    assert _outcome_lines(caplog) == [expected]


async def test_a_correct_pairing_code_logs_paired_to_the_agent(conn_repo, caplog) -> None:
    await _two_agents(conn_repo)
    mgr = ConnectorManager()
    code = mgr.generate_pairing_code("conn-1", "bot")

    with caplog.at_level("INFO", logger=_INBOUND_LOGGER):
        await dispatch_inbound(
            "conn-1", _envelope(is_dm=True, channel_id="dm-1", text=code), manager=mgr
        )

    assert _outcome_lines(caplog) == [
        "connector inbound: connector=conn-1 kind=dm channel=dm-1 peer=peer-1 outcome=paired to bot"
    ]


async def test_inbound_log_lines_never_carry_message_content(conn_repo, caplog) -> None:
    """No record of any level from ``the_one.connectors`` holds the text, the sender's name
    or username, or a pairing code (right or wrong)."""
    factory = await _two_agents(conn_repo)
    entries = ConnectorEntryRepository(conn_repo.conn)
    await entries.add_channel("conn-1", "ch-1", "bot", always_listen=False)
    await entries.pair_peer("conn-1", "peer-1", "bot")
    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager()
    good_code = mgr.generate_pairing_code("conn-1", "bot")
    sentinels = [
        "TEXTSENTINEL-4471",
        "NAMESENTINEL-5582",
        "USERSENTINEL-6693",
        "WRONGCODE-7704",
        good_code,
    ]

    def env(**kw):
        return _envelope(peer_name="NAMESENTINEL-5582", peer_username="USERSENTINEL-6693", **kw)

    with caplog.at_level("DEBUG", logger="the_one.connectors"):
        # a wrong code, then the right one (a stranger's DM), then routed, not-mentioned,
        # /new, an unowned channel and a text that matches a pairing-code shape
        await dispatch_inbound(
            "conn-1",
            env(is_dm=True, peer_id="peer-8", channel_id="dm-8", text="WRONGCODE-7704"),
            manager=mgr,
        )
        await dispatch_inbound(
            "conn-1",
            env(is_dm=True, peer_id="peer-8", channel_id="dm-8", text=good_code),
            manager=mgr,
        )
        for kw in (
            dict(mentions_bot=True, text="TEXTSENTINEL-4471"),
            dict(text="TEXTSENTINEL-4471"),
            dict(text="/new"),
            dict(channel_id="nowhere", text="TEXTSENTINEL-4471"),
        ):
            await _send(factory, env(**kw))

    assert _outcome_lines(caplog)  # the lines were produced, so the absence below is meaningful
    for record in caplog.records:
        if record.name.startswith("the_one.connectors"):
            rendered = record.getMessage() + " " + str(record.args) + " " + str(record.exc_text)
            for sentinel in sentinels:
                assert sentinel not in rendered
