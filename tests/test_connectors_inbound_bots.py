"""Sortie 24 leg 1 (DD2/DD3/DD5/DD8): bot admission in ``dispatch_inbound``.

A foreign bot's message reaches ``dispatch_inbound`` (the plugins no longer filter it). It is
admitted only through an operator-added bot row (``connector_peers.is_bot = 1``); a bot never
pairs; a bot row is for bots in DMs and pairing; a channel answers a bot only when the
channel's owner is the bot row's owner; an agent answers 5 bot messages in a row in one chat.

Tests seed bot rows with SQL (the add route is leg 2) and observe through the squawk-0459
outcome log line and the pairing spy.
"""

from __future__ import annotations

import asyncio
import logging

import pytest

from the_one.agent.config import AgentConfig
from the_one.agent.factory import set_factory
from the_one.config import settings
from the_one.connectors import registry
from the_one.connectors.base import InboundEnvelope
from the_one.connectors.bot_replies import BOT_REPLY_CAP, BotReplyCap
from the_one.connectors.delivery import authorized_agent_for
from the_one.connectors.inbound import dispatch_inbound
from the_one.connectors.manager import ConnectorManager, set_manager
from the_one.connectors.stub import StubPlugin
from the_one.db.connection import get_connection
from the_one.db.connector_entries import ConnectorEntryRepository, PairOutcome
from the_one.db.models import Connector
from the_one.db.repositories import (
    ChatSessionRepository,
    ConnectorDirectoryRepository,
    ConnectorRepository,
    SQLiteAgentStore,
)
from the_one.encryption import get_encryptor

LOGGER = "the_one.connectors.inbound"


def _envelope(**overrides) -> InboundEnvelope:
    base = dict(
        platform="stub",
        connector_id="conn-1",
        channel_id="ch-1",
        thread_id=None,
        peer_id="bot-9",
        peer_name="OtherBot",
        text="hello",
        is_dm=False,
        mentions_bot=True,
        is_bot=True,
    )
    base.update(overrides)
    return InboundEnvelope(**base)


@pytest.fixture(autouse=True)
def _reset():
    StubPlugin.reset_for_test()
    registry.clear_for_test()
    yield
    StubPlugin.reset_for_test()
    registry.clear_for_test()
    set_factory(None)
    set_manager(None)


@pytest.fixture
async def conn(isolated_db):
    return await get_connection()


@pytest.fixture
async def conn_repo(conn) -> ConnectorRepository:
    repo = ConnectorRepository(conn, get_encryptor(settings.data_dir))
    await repo.create(Connector(id="conn-1", name="Test", type="stub", config={}))
    store = SQLiteAgentStore(conn)
    for name in ("alpha", "beta"):
        await store.save(AgentConfig(name=name))
    return repo


@pytest.fixture
def entries(conn) -> ConnectorEntryRepository:
    return ConnectorEntryRepository(conn)


@pytest.fixture
def spy(monkeypatch):
    """Record every ``consume_pairing_code`` call on the manager class."""
    calls: list[tuple] = []
    real = ConnectorManager.consume_pairing_code

    def _spy(self, connector_id, text):
        calls.append((connector_id, text))
        return real(self, connector_id, text)

    monkeypatch.setattr(ConnectorManager, "consume_pairing_code", _spy)
    return calls


async def _row(conn, peer_id, agent, *, is_bot, connector_id="conn-1") -> None:
    await conn.execute(
        "INSERT INTO connector_peers (connector_id, peer_id, agent_name, paired_at, is_bot) "
        "VALUES (?, ?, ?, 't', ?)",
        (connector_id, peer_id, agent, 1 if is_bot else 0),
    )
    await conn.commit()


async def _channel(entries, channel_id="ch-1", agent="alpha", always_listen=True) -> None:
    await entries.add_channel("conn-1", channel_id, agent, always_listen=always_listen)


def _outcomes(caplog) -> list[str]:
    return [
        r.getMessage().split("outcome=", 1)[1]
        for r in caplog.records
        if r.name == LOGGER and "outcome=" in r.getMessage()
    ]


async def _dispatch(env, mgr=None, caplog=None) -> str:
    """Dispatch one envelope; return the last outcome logged."""
    mgr = mgr or ConnectorManager()
    before = len(_outcomes(caplog)) if caplog is not None else 0
    await dispatch_inbound("conn-1", env, manager=mgr)
    return _outcomes(caplog)[before:][-1] if caplog is not None else ""


@pytest.fixture(autouse=True)
def _info(caplog):
    caplog.set_level(logging.INFO, logger=LOGGER)


# ── DD3: no row, drop ────────────────────────────────────────────────────


async def test_a_bot_with_no_row_is_dropped_in_a_channel(conn_repo, entries, conn, caplog):
    await _channel(entries)
    out = await _dispatch(_envelope(), caplog=caplog)
    assert out == "dropped: unknown bot"
    assert await entries.peer("conn-1", "bot-9") is None
    assert await ConnectorDirectoryRepository(conn).get("conn-1", "peer", "bot-9") is None


async def test_a_bot_with_no_row_never_pairs_even_with_the_live_code(
    conn_repo, entries, spy, caplog
):
    mgr = ConnectorManager()
    code = mgr.generate_pairing_code("conn-1")
    out = await _dispatch(_envelope(is_dm=True, text=code, channel_id="dm-1"), mgr, caplog)
    assert out == "dropped: unknown bot"
    assert spy == []  # the code was never looked at
    assert await entries.peer("conn-1", "bot-9") is None
    assert mgr.consume_pairing_code("conn-1", code) is not None  # still valid


async def test_a_group_anonymous_bot_or_sender_chat_post_is_an_unknown_bot(
    conn_repo, entries, caplog
):
    await _channel(entries)
    env = _envelope(peer_id="1087968824", peer_name="Group", mentions_bot=False)
    assert await _dispatch(env, caplog=caplog) == "dropped: unknown bot"


# ── DD3: DMs ─────────────────────────────────────────────────────────────


async def test_a_bot_dm_routes_to_the_row_owner(conn_repo, conn, caplog):
    await _row(conn, "bot-9", "alpha", is_bot=True)
    out = await _dispatch(_envelope(is_dm=True, channel_id="dm-9"), caplog=caplog)
    assert out == "routed to alpha (bot)"


async def test_a_bot_dm_from_an_unowned_row_is_no_owner_and_the_code_is_not_consumed(
    conn_repo, conn, spy, caplog
):
    await _row(conn, "bot-9", None, is_bot=True)
    mgr = ConnectorManager()
    code = mgr.generate_pairing_code("conn-1", "alpha")
    out = await _dispatch(_envelope(is_dm=True, text=code, channel_id="dm-9"), mgr, caplog)
    assert out == "dropped: no owner"
    assert spy == []
    assert (await ConnectorEntryRepository(conn).peer("conn-1", "bot-9")).agent_name is None
    assert mgr.consume_pairing_code("conn-1", code) is not None  # the code is still live


# ── DD3: channels ────────────────────────────────────────────────────────


async def test_a_bot_in_a_channel_is_admitted_when_the_channel_owner_is_its_owner(
    conn_repo, entries, conn, caplog
):
    await _channel(entries, agent="alpha")
    await _row(conn, "bot-9", "alpha", is_bot=True)
    assert await _dispatch(_envelope(), caplog=caplog) == "routed to alpha (bot)"
    # Directory: envelope and row agree (bot on a bot row), so the name is recorded.
    entry = await ConnectorDirectoryRepository(conn).get("conn-1", "peer", "bot-9")
    assert entry is not None and entry.display_name == "OtherBot"


async def test_a_bot_in_a_channel_owned_by_another_agent_is_dropped(
    conn_repo, entries, conn, caplog
):
    await _channel(entries, agent="beta")
    await _row(conn, "bot-9", "alpha", is_bot=True)
    out = await _dispatch(_envelope(), caplog=caplog)
    assert out == "dropped: bot not on for this channel's agent"


async def test_an_unowned_bot_row_in_an_owned_channel_is_dropped(conn_repo, entries, conn, caplog):
    await _channel(entries, agent="alpha")
    await _row(conn, "bot-9", None, is_bot=True)
    out = await _dispatch(_envelope(), caplog=caplog)
    assert out == "dropped: bot not on for this channel's agent"


async def test_a_bot_in_an_unowned_channel_is_no_owner(conn_repo, entries, conn, caplog):
    await _row(conn, "bot-9", "alpha", is_bot=True)
    assert await _dispatch(_envelope(), caplog=caplog) == "dropped: no owner"


async def test_a_bot_slash_new_is_ordinary_text_not_a_reset(conn_repo, entries, conn, caplog):
    await _channel(entries)
    await _row(conn, "bot-9", "alpha", is_bot=True)
    out = await _dispatch(_envelope(text="/new"), caplog=caplog)
    assert out == "routed to alpha (bot)"  # not "/new"


async def test_a_bot_that_is_not_mentioned_gets_the_bot_suffix_and_is_not_counted(
    conn_repo, entries, conn, caplog
):
    await _channel(entries, always_listen=False)
    await _row(conn, "bot-9", "alpha", is_bot=True)
    mgr = ConnectorManager()
    for _ in range(BOT_REPLY_CAP + 2):
        out = await _dispatch(_envelope(mentions_bot=False), mgr, caplog)
        assert out == "not mentioned (no reply) (bot)"
    # None of those counted: a mentioned one is still answered.
    assert await _dispatch(_envelope(), mgr, caplog) == "routed to alpha (bot)"


# ── DD2: the bot-row rule ────────────────────────────────────────────────


async def test_a_person_dm_from_a_bot_row_is_dropped_and_touches_nothing(
    conn_repo, conn, spy, caplog
):
    await _row(conn, "p-1", None, is_bot=True)
    mgr = ConnectorManager()
    code = mgr.generate_pairing_code("conn-1", "alpha")
    env = _envelope(
        peer_id="p-1", peer_name="Dana", is_bot=False, is_dm=True, text=code, channel_id="dm-1"
    )
    assert await _dispatch(env, mgr, caplog) == "dropped: not a bot"
    assert spy == []  # the pairing code was not consumed
    row = await ConnectorEntryRepository(conn).peer("conn-1", "p-1")
    assert (row.agent_name, row.is_bot) == (None, True)  # unchanged, not claimed
    assert await ConnectorDirectoryRepository(conn).get("conn-1", "peer", "p-1") is None
    assert mgr.consume_pairing_code("conn-1", code) is not None  # still live
    assert await ChatSessionRepository(conn).list() == []


async def test_a_person_in_a_channel_ignores_the_bot_row_and_is_admitted_by_the_owner(
    conn_repo, entries, conn, caplog
):
    await _channel(entries, agent="alpha")
    await _row(conn, "p-1", None, is_bot=True)
    env = _envelope(peer_id="p-1", peer_name="Dana", is_bot=False)
    assert await _dispatch(env, caplog=caplog) == "routed to alpha"
    # Mismatched envelope and row: nothing is recorded in the directory.
    assert await ConnectorDirectoryRepository(conn).get("conn-1", "peer", "p-1") is None


async def test_a_bot_message_heals_a_person_row_and_follows_the_bot_rules(
    conn_repo, entries, conn, caplog
):
    """A v58 carry-over: a bot row that the upgrade stored as a person."""
    await _channel(entries, agent="alpha")
    await _row(conn, "bot-9", "alpha", is_bot=False)
    assert await _dispatch(_envelope(), caplog=caplog) == "routed to alpha (bot)"
    assert (await entries.peer("conn-1", "bot-9")).is_bot is True
    # Idempotent: a second message changes nothing and still routes.
    assert await _dispatch(_envelope(), caplog=caplog) == "routed to alpha (bot)"
    assert (await entries.peer("conn-1", "bot-9")).is_bot is True


async def test_a_healed_bot_is_answered_only_by_its_own_agent(conn_repo, entries, conn, caplog):
    """The DD2 behavior change: a v58-carried bot owned by alpha, in a channel beta owns, was
    answered by beta before sortie 24 and is dropped now."""
    await _channel(entries, agent="beta")
    await _row(conn, "bot-9", "alpha", is_bot=False)
    out = await _dispatch(_envelope(), caplog=caplog)
    assert out == "dropped: bot not on for this channel's agent"
    assert (await entries.peer("conn-1", "bot-9")).is_bot is True  # healed all the same


async def test_a_healed_unowned_bot_dm_with_the_live_code_does_not_consume_it(
    conn_repo, conn, spy, caplog
):
    await _row(conn, "bot-9", None, is_bot=False)
    mgr = ConnectorManager()
    code = mgr.generate_pairing_code("conn-1")
    out = await _dispatch(_envelope(is_dm=True, text=code, channel_id="dm-9"), mgr, caplog)
    assert out == "dropped: no owner"
    assert spy == []


async def test_a_person_dm_on_a_person_row_still_works_and_pairs(conn_repo, entries, spy, caplog):
    mgr = ConnectorManager()
    code = mgr.generate_pairing_code("conn-1", "alpha")
    env = _envelope(
        peer_id="p-2", peer_name="Eve", is_bot=False, is_dm=True, text=code, channel_id="dm-2"
    )
    assert await _dispatch(env, mgr, caplog) == "paired to alpha"
    assert len(spy) == 1
    assert (await entries.peer("conn-1", "p-2")).is_bot is False


async def test_pair_peer_never_claims_a_bot_row(conn_repo, entries, conn):
    await _row(conn, "bot-9", None, is_bot=True)
    outcome = await entries.pair_peer("conn-1", "bot-9", "alpha", name="Mallory", username="m")
    assert outcome == PairOutcome.UNCHANGED
    row = await entries.peer("conn-1", "bot-9")
    assert (row.agent_name, row.is_bot) == (None, True)
    assert await ConnectorDirectoryRepository(conn).get("conn-1", "peer", "bot-9") is None


async def test_mark_bot_is_idempotent_and_list_peers_carries_is_bot(conn_repo, entries, conn):
    await _row(conn, "p-1", None, is_bot=False)
    await _row(conn, "b-1", None, is_bot=True)
    assert await entries.mark_bot("conn-1", "p-1") is True
    assert await entries.mark_bot("conn-1", "p-1") is False
    assert await entries.mark_bot("conn-1", "nobody") is False
    listed = {p["peer_id"]: p["is_bot"] for p in await entries.list_peers("conn-1")}
    assert listed == {"p-1": True, "b-1": True}


# ── DD5: the cap ─────────────────────────────────────────────────────────


class _Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> _Clock:
    return _Clock()


@pytest.fixture
def capped_manager(clock) -> ConnectorManager:
    mgr = ConnectorManager()
    mgr.bot_replies = BotReplyCap(clock)
    return mgr


async def _seed_bot_in_channel(entries, conn, channel="ch-1", always_listen=True):
    await _channel(entries, channel, "alpha", always_listen)
    if await entries.peer("conn-1", "bot-9") is None:
        await _row(conn, "bot-9", "alpha", is_bot=True)


async def test_the_sixth_bot_message_in_a_row_is_dropped_and_no_turn_runs(
    conn_repo, entries, conn, capped_manager, caplog
):
    await _seed_bot_in_channel(entries, conn)
    for _ in range(BOT_REPLY_CAP):
        assert await _dispatch(_envelope(), capped_manager, caplog) == "routed to alpha (bot)"
    out = await _dispatch(_envelope(), capped_manager, caplog)
    assert out == "dropped: bot reply cap (5)"
    assert await ChatSessionRepository(conn).list() == []  # no factory, nothing ran


async def test_a_person_in_the_chat_resets_the_count_even_unmentioned(
    conn_repo, entries, conn, capped_manager, caplog
):
    await _seed_bot_in_channel(entries, conn, always_listen=False)
    for _ in range(BOT_REPLY_CAP):
        await _dispatch(_envelope(), capped_manager, caplog)
    assert await _dispatch(_envelope(), capped_manager, caplog) == "dropped: bot reply cap (5)"
    # An unmentioned person message in an Always-listen-off channel still resets.
    person = _envelope(peer_id="p-1", peer_name="Dana", is_bot=False, mentions_bot=False)
    assert await _dispatch(person, capped_manager, caplog) == "not mentioned (no reply)"
    assert await _dispatch(_envelope(), capped_manager, caplog) == "routed to alpha (bot)"


async def test_a_quiet_ten_minutes_resets_and_a_capped_message_does_not_refresh(
    conn_repo, entries, conn, capped_manager, caplog, clock
):
    await _seed_bot_in_channel(entries, conn)
    for _ in range(BOT_REPLY_CAP):
        await _dispatch(_envelope(), capped_manager, caplog)  # counted at t=1000
    clock.now += 400
    assert await _dispatch(_envelope(), capped_manager, caplog) == "dropped: bot reply cap (5)"
    clock.now += 201  # t=1601: 601 s after the last COUNTED message, only 201 after the drop
    assert await _dispatch(_envelope(), capped_manager, caplog) == "routed to alpha (bot)"


async def test_the_idle_reset_does_not_fire_inside_the_window(
    conn_repo, entries, conn, capped_manager, caplog, clock
):
    await _seed_bot_in_channel(entries, conn)
    for _ in range(BOT_REPLY_CAP):
        await _dispatch(_envelope(), capped_manager, caplog)
        clock.now += 100
    assert await _dispatch(_envelope(), capped_manager, caplog) == "dropped: bot reply cap (5)"


async def test_two_threads_in_one_channel_count_independently(
    conn_repo, entries, conn, capped_manager, caplog
):
    await _seed_bot_in_channel(entries, conn)
    for _ in range(BOT_REPLY_CAP):
        await _dispatch(_envelope(thread_id="t-1"), capped_manager, caplog)
    assert (
        await _dispatch(_envelope(thread_id="t-1"), capped_manager, caplog)
        == "dropped: bot reply cap (5)"
    )
    assert await _dispatch(_envelope(thread_id="t-2"), capped_manager, caplog) == (
        "routed to alpha (bot)"
    )
    assert await _dispatch(_envelope(), capped_manager, caplog) == "routed to alpha (bot)"


async def test_a_dm_counts_under_its_own_chat_key(conn_repo, entries, conn, capped_manager, caplog):
    await _row(conn, "bot-9", "alpha", is_bot=True)
    dm = _envelope(is_dm=True, channel_id="dm-9")
    for _ in range(BOT_REPLY_CAP):
        await _dispatch(dm, capped_manager, caplog)
    assert await _dispatch(dm, capped_manager, caplog) == "dropped: bot reply cap (5)"
    assert ("conn-1", "dm-9", None) in capped_manager.bot_replies._counts


async def test_concurrent_bot_envelopes_never_overshoot_the_cap(
    conn_repo, entries, conn, capped_manager, caplog
):
    await _seed_bot_in_channel(entries, conn)
    await asyncio.gather(
        *(dispatch_inbound("conn-1", _envelope(), manager=capped_manager) for _ in range(12))
    )
    outcomes = _outcomes(caplog)
    assert outcomes.count("routed to alpha (bot)") == BOT_REPLY_CAP
    assert outcomes.count("dropped: bot reply cap (5)") == 12 - BOT_REPLY_CAP


# ── DD8: outbound ────────────────────────────────────────────────────────


async def _typed_connector(conn, connector_id, ctype):
    repo = ConnectorRepository(conn, get_encryptor(settings.data_dir))
    await repo.create(
        Connector(id=connector_id, name=connector_id, type=ctype, secrets={"token": "t"})
    )


async def test_a_discord_dm_to_a_bot_row_is_not_authorized_but_a_person_row_is(conn_repo, conn):
    await _typed_connector(conn, "d-1", "discord")
    await _row(conn, "bot-1", "alpha", is_bot=True, connector_id="d-1")
    await _row(conn, "person-1", "alpha", is_bot=False, connector_id="d-1")
    assert await authorized_agent_for(conn, "d-1", peer_id="bot-1") is None
    assert await authorized_agent_for(conn, "d-1", peer_id="person-1") == "alpha"


async def test_a_telegram_dm_to_a_bot_row_is_unchanged(conn_repo, conn):
    await _typed_connector(conn, "t-1", "telegram")
    await _row(conn, "bot-1", "alpha", is_bot=True, connector_id="t-1")
    assert await authorized_agent_for(conn, "t-1", peer_id="bot-1") == "alpha"


async def test_the_destination_lookup_omits_a_discord_bot_row_but_keeps_telegram_and_people(
    conn_repo, conn
):
    await _typed_connector(conn, "d-1", "discord")
    await _typed_connector(conn, "t-1", "telegram")
    directory = ConnectorDirectoryRepository(conn)
    for cid, pid, bot in (
        ("d-1", "dbot", True),
        ("d-1", "dperson", False),
        ("t-1", "tbot", True),
    ):
        await _row(conn, pid, "alpha", is_bot=bot, connector_id=cid)
        await directory.upsert(
            connector_id=cid,
            kind="peer",
            platform_id=pid,
            thread_id=None,
            display_name=f"name-{pid}",
            username=None,
        )
    found = {e.platform_id for e in await directory.search("alpha", "name-")}
    assert found == {"dperson", "tbot"}
