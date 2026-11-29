"""Tests for ``the_one.connectors.discord.plugin`` — envelope translation
(AC-7), Protocol conformance (AC-8), production registration (AC-9), and
the close-code-policy chain through ``ConnectorManager`` (AC-4/AC-5).
Mission 23 Flight 3 Leg 1. All against the fake gateway + a mocked
``httpx`` transport — no live network.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest

from tests._discord_gateway_fixture import FakeGateway
from the_one.connectors import registry
from the_one.connectors.base import ConnectorClient, ConnectorPlugin
from the_one.connectors.discord._rest import RestClient
from the_one.connectors.discord.plugin import DiscordClient, DiscordPlugin, _AccountState
from the_one.connectors.manager import ConnectorManager
from the_one.db.models import Connector
from the_one.encryption import get_encryptor

BOT_ID = "bot-1"


def _account(account_id: str = "acc-1", token: str = "tok") -> Connector:
    return Connector(id=account_id, name="Test Discord", type="discord", secrets={"token": token})


async def _channel_type_handler(request: httpx.Request) -> httpx.Response:
    channel_id = request.url.path.rsplit("/", 1)[-1]
    types = {"guild-text-1": 0, "thread-1": 11}
    body = {"id": channel_id, "type": types.get(channel_id, 0)}
    if channel_id == "thread-1":
        body["parent_id"] = "guild-text-1"  # DD3: a thread names its parent channel
    return httpx.Response(200, json=body)


@pytest.fixture(autouse=True)
def _reset_registry():
    registry.clear_for_test()
    yield
    registry.clear_for_test()


# ── AC-7: envelope translation ──────────────────────────────────────────


async def test_translate_message_create_fields_self_webhook_drop_and_foreign_bot_kept(
    tmp_path: Path,
):
    """DD-4 amended 2026-09-01: self/webhook drop unconditionally; a
    foreign bot that is not a paired peer (this account has none) also drops — see
    ``test_foreign_bot_that_is_paired_is_translated_like_a_peer`` for the
    paired-bot counterpart, which this test used to blanket-forbid."""

    async def gw_handler(session):
        await session.send_hello(heartbeat_interval_ms=10_000)
        await session.recv_json(timeout=5)
        await session.send_ready(
            session_id="s1",
            resume_gateway_url="ws://ignored",
            user_id=BOT_ID,
            username="TestBot",
            private_channels=[{"id": "dm-channel-1", "type": 1}],
        )
        await session.send_message_create(
            {
                "channel_id": "dm-channel-1",
                "content": "hello dm",
                "author": {"id": "peer-1", "username": "Alice", "global_name": "Alice G"},
                "mentions": [],
            },
            seq=2,
        )
        await session.send_message_create(
            {
                "channel_id": "guild-text-1",
                "content": "hey <@bot-1>",
                "author": {"id": "peer-2", "username": "Bob"},
                "mentions": [{"id": BOT_ID}],
            },
            seq=3,
        )
        await session.send_message_create(
            {
                "channel_id": "thread-1",
                "content": "in a thread",
                "author": {"id": "peer-3", "username": "Carl"},
                "mentions": [],
            },
            seq=4,
        )
        await session.send_message_create(
            {
                "channel_id": "guild-text-1",
                "content": "bot noise",
                "author": {"id": "other-bot", "username": "OtherBot", "bot": True},
                "mentions": [],
            },
            seq=5,
        )
        await session.send_message_create(
            {
                "channel_id": "guild-text-1",
                "content": "webhook noise",
                "author": {"id": "webhook-user", "username": "Webhook"},
                "webhook_id": "wh-1",
                "mentions": [],
            },
            seq=6,
        )
        await session.send_message_create(
            {
                "channel_id": "guild-text-1",
                "content": "self echo",
                "author": {"id": BOT_ID, "username": "TestBot"},
                "mentions": [],
            },
            seq=7,
        )
        await asyncio.sleep(0.4)

    gw = FakeGateway(gw_handler)
    url = await gw.start()
    plugin = DiscordPlugin(
        gateway_url=url, rest_transport=httpx.MockTransport(_channel_type_handler)
    )
    encryptor = get_encryptor(tmp_path)
    account = _account()
    inbound = []

    async def on_inbound(envelope):
        inbound.append(envelope)

    client = await plugin.connect(account, encryptor, on_inbound)
    try:
        await asyncio.sleep(0.3)
        # Self and webhook messages drop; the foreign bot is translated (sortie 24 DD1).
        assert len(inbound) == 4
        dm, mention, thread_msg, bot_msg = inbound
        assert bot_msg.is_bot is True and bot_msg.peer_id == "other-bot"
        assert not any(e.is_bot for e in (dm, mention, thread_msg))

        assert dm.is_dm is True
        assert dm.thread_id is None
        assert dm.mentions_bot is False
        assert dm.peer_name == "Alice G"
        assert dm.peer_id == "peer-1"
        assert dm.text == "hello dm"

        assert mention.is_dm is False
        assert mention.mentions_bot is True
        assert mention.peer_name == "Bob"  # no global_name -> username fallback
        assert mention.thread_id is None

        assert thread_msg.is_dm is False
        assert thread_msg.thread_id == "thread-1"
        # DD3: a thread routes as its parent channel; the thread id stays in thread_id.
        assert thread_msg.channel_id == "guild-text-1"
    finally:
        await plugin.disconnect(client)
        await gw.stop()


async def test_message_create_before_ready_processed_is_dropped_not_dispatched(tmp_path: Path):
    """Edge case: a fresh ``_AccountState`` has no ``bot_user_id`` yet — a
    translate call in that state must drop cleanly rather than emit an
    envelope with a wrong ``mentions_bot``."""
    from the_one.connectors.discord.plugin import _translate_message_create

    state = _AccountState()  # bot_user_id still None
    rest = RestClient("tok", base_url="https://discord.test/api/v10")
    try:
        envelope = await _translate_message_create(
            state,
            rest,
            {"channel_id": "c1", "content": "hi", "author": {"id": "u1"}, "mentions": []},
            "acc-1",
        )
        assert envelope is None
    finally:
        await rest.aclose()


# ── DD-4 amendment (sortie 24 DD1): self/webhook drop, foreign bots translated ──


async def test_self_authored_message_is_dropped_unconditionally():
    """(a) The bot's own author id drops, even flagged ``bot`` — self-drop is unconditional,
    checked before any bot translation."""
    from the_one.connectors.discord.plugin import _translate_message_create

    state = _AccountState(bot_user_id=BOT_ID)
    rest = RestClient("tok", base_url="https://discord.test/api/v10")
    try:
        envelope = await _translate_message_create(
            state,
            rest,
            {
                "channel_id": "c1",
                "content": "self echo",
                "author": {"id": BOT_ID, "username": "TestBot"},
                "mentions": [],
            },
            "acc-1",
        )
        assert envelope is None
    finally:
        await rest.aclose()


async def test_webhook_authored_message_is_dropped_unconditionally():
    """(b) A webhook-authored message drops, even flagged ``bot`` — webhook-drop is
    unconditional, same as self."""
    from the_one.connectors.discord.plugin import _translate_message_create

    state = _AccountState(bot_user_id=BOT_ID)
    rest = RestClient("tok", base_url="https://discord.test/api/v10")
    try:
        envelope = await _translate_message_create(
            state,
            rest,
            {
                "channel_id": "c1",
                "content": "webhook noise",
                "author": {"id": "webhook-user", "username": "Webhook"},
                "webhook_id": "wh-1",
                "mentions": [],
            },
            "acc-1",
        )
        assert envelope is None
    finally:
        await rest.aclose()


async def test_foreign_bot_is_translated_with_is_bot_set():
    """(c) A foreign bot author is no longer dropped by the plugin (sortie 24 DD1): it is
    translated with ``is_bot=True`` and ``dispatch_inbound`` decides admission."""
    from the_one.connectors.discord.plugin import _translate_message_create

    state = _AccountState(bot_user_id=BOT_ID)
    rest = RestClient(
        "tok",
        base_url="https://discord.test/api/v10",
        transport=httpx.MockTransport(_channel_type_handler),
    )
    try:
        envelope = await _translate_message_create(
            state,
            rest,
            {
                "channel_id": "guild-text-1",
                "content": "bot noise",
                "author": {"id": "other-bot", "username": "OtherBot", "bot": True},
                "mentions": [],
            },
            "acc-1",
        )
        assert envelope is not None
        assert envelope.is_bot is True
        assert envelope.peer_id == "other-bot"
    finally:
        await rest.aclose()


async def test_foreign_bot_translation_carries_name_and_mention():
    """(d) A foreign bot author is translated into an ``InboundEnvelope`` exactly like a
    human peer, with ``is_bot=True``; a missing ``bot`` field on a person means ``False``."""
    from the_one.connectors.discord.plugin import _translate_message_create

    state = _AccountState(bot_user_id=BOT_ID)
    rest = RestClient(
        "tok",
        base_url="https://discord.test/api/v10",
        transport=httpx.MockTransport(_channel_type_handler),
    )
    try:
        envelope = await _translate_message_create(
            state,
            rest,
            {
                "channel_id": "guild-text-1",
                "content": "driver says hi <@bot-1>",
                "author": {"id": "driver-bot", "username": "DriverBot", "bot": True},
                "mentions": [{"id": BOT_ID}],
            },
            "acc-1",
        )
        assert envelope is not None
        assert envelope.peer_id == "driver-bot"
        assert envelope.peer_name == "DriverBot"
        assert envelope.mentions_bot is True
        assert envelope.is_bot is True
    finally:
        await rest.aclose()


async def test_human_authored_message_is_unaffected_by_the_amendment():
    """(e) A non-bot author's message is translated exactly as before, ``is_bot`` False."""
    from the_one.connectors.discord.plugin import _translate_message_create

    state = _AccountState(bot_user_id=BOT_ID)
    rest = RestClient(
        "tok",
        base_url="https://discord.test/api/v10",
        transport=httpx.MockTransport(_channel_type_handler),
    )
    try:
        envelope = await _translate_message_create(
            state,
            rest,
            {
                "channel_id": "guild-text-1",
                "content": "hi",
                "author": {"id": "peer-9", "username": "Dana"},
                "mentions": [],
            },
            "acc-1",
        )
        assert envelope is not None
        assert envelope.peer_id == "peer-9"
        assert envelope.peer_name == "Dana"
    finally:
        await rest.aclose()


async def _translate_with(d: dict):
    from the_one.connectors.discord.plugin import _translate_message_create

    state = _AccountState(bot_user_id=BOT_ID)
    rest = RestClient(
        "tok",
        base_url="https://discord.test/api/v10",
        transport=httpx.MockTransport(_channel_type_handler),
    )
    try:
        return await _translate_message_create(
            state, rest, {"channel_id": "guild-text-1", "content": "hi", **d}, "acc-1"
        )
    finally:
        await rest.aclose()


async def test_a_reply_to_our_bots_message_is_a_mention():
    """Sortie 24 DD4: ``referenced_message.author.id`` equal to our id counts, because a bot
    replying through the API does not ping the author."""
    envelope = await _translate_with(
        {
            "author": {"id": "p1", "username": "Dana"},
            "mentions": [],
            "referenced_message": {"author": {"id": BOT_ID}},
        }
    )
    assert envelope is not None and envelope.mentions_bot is True


async def test_a_reply_to_someone_else_or_a_deleted_message_is_not_a_mention():
    other = await _translate_with(
        {
            "author": {"id": "p1", "username": "Dana"},
            "mentions": [],
            "referenced_message": {"author": {"id": "someone-else"}},
        }
    )
    deleted = await _translate_with(
        {"author": {"id": "p1", "username": "Dana"}, "mentions": [], "referenced_message": None}
    )
    assert other is not None and other.mentions_bot is False
    assert deleted is not None and deleted.mentions_bot is False


async def test_translate_message_create_sets_peer_username_from_author():
    """AC-4: peer_username flows from the discord construction site
    (author.username) -- distinct from peer_name, which prefers
    global_name."""
    from the_one.connectors.discord.plugin import _translate_message_create

    state = _AccountState(bot_user_id=BOT_ID)
    rest = RestClient(
        "tok",
        base_url="https://discord.test/api/v10",
        transport=httpx.MockTransport(_channel_type_handler),
    )
    try:
        envelope = await _translate_message_create(
            state,
            rest,
            {
                "channel_id": "guild-text-1",
                "content": "hi",
                "author": {"id": "peer-9", "username": "dana_handle", "global_name": "Dana G"},
                "mentions": [],
            },
            "acc-1",
        )
        assert envelope is not None
        assert envelope.peer_name == "Dana G"
        assert envelope.peer_username == "dana_handle"
    finally:
        await rest.aclose()


# ── AC-5: directory channel-name capture ────────────────────────────────


async def _channel_type_and_name_handler(request: httpx.Request) -> httpx.Response:
    channel_id = request.url.path.rsplit("/", 1)[-1]
    catalog = {
        "guild-text-1": {"type": 0, "name": "general"},
        "thread-1": {"type": 11, "name": "my-thread", "parent_id": "guild-text-1"},
        "orphan-thread": {"type": 11, "name": "orphan"},  # get_channel gave no parent
        "dm-channel-1": {"type": 1},  # Discord DMs carry no "name".
        # Group DMs (type=3) differ in shape from a 1:1 DM: Discord's
        # schema carries a "name" key that is nullable rather than
        # simply absent. Modeled explicitly (not just omitted) so this
        # fixture exercises the present-but-null case, not merely a
        # missing key.
        "group-dm-channel-1": {"type": 3, "name": None},
    }
    return httpx.Response(200, json={"id": channel_id, **catalog.get(channel_id, {"type": 0})})


async def test_channel_name_capture_upserts_directory_entry(isolated_db):
    """AC-5: the existing channel-resolution path upserts (channel id,
    name) into the directory."""
    from the_one.connectors.discord.plugin import _translate_message_create
    from the_one.db.connection import get_connection
    from the_one.db.repositories import ConnectorDirectoryRepository

    state = _AccountState(bot_user_id=BOT_ID)
    rest = RestClient(
        "tok",
        base_url="https://discord.test/api/v10",
        transport=httpx.MockTransport(_channel_type_and_name_handler),
    )
    try:
        envelope = await _translate_message_create(
            state,
            rest,
            {
                "channel_id": "guild-text-1",
                "content": "hi",
                "author": {"id": "peer-9", "username": "Dana"},
                "mentions": [],
            },
            "acc-1",
        )
        assert envelope is not None
    finally:
        await rest.aclose()

    conn = await get_connection()
    entry = await ConnectorDirectoryRepository(conn).get("acc-1", "channel", "guild-text-1")
    assert entry is not None
    assert entry.display_name == "general"
    assert entry.thread_id is None


async def test_channel_name_capture_thread_shape_stores_thread_id_alongside(isolated_db):
    """AC-5: a thread-typed channel stores the DD-4 thread shape --
    platform_id is the thread's own send-addressable id, thread_id
    carried alongside it."""
    from the_one.connectors.discord.plugin import _translate_message_create
    from the_one.db.connection import get_connection
    from the_one.db.repositories import ConnectorDirectoryRepository

    state = _AccountState(bot_user_id=BOT_ID)
    rest = RestClient(
        "tok",
        base_url="https://discord.test/api/v10",
        transport=httpx.MockTransport(_channel_type_and_name_handler),
    )
    try:
        envelope = await _translate_message_create(
            state,
            rest,
            {
                "channel_id": "thread-1",
                "content": "in a thread",
                "author": {"id": "peer-9", "username": "Dana"},
                "mentions": [],
            },
            "acc-1",
        )
        assert envelope is not None
        assert envelope.thread_id == "thread-1"
        # DD3: emitted as its parent channel; the thread's directory row carries parent_id
        assert envelope.channel_id == "guild-text-1"
    finally:
        await rest.aclose()

    conn = await get_connection()
    entry = await ConnectorDirectoryRepository(conn).get("acc-1", "channel", "thread-1")
    assert entry is not None
    assert entry.display_name == "my-thread"
    assert entry.thread_id == "thread-1"
    assert entry.parent_id == "guild-text-1"
    plain = await ConnectorDirectoryRepository(conn).get("acc-1", "channel", "guild-text-1")
    assert plain is None or plain.parent_id is None


# ── Sortie 23 DD13: list_channels / describe_channel (recorded request/response fakes) ──

_GUILDS = [
    {"id": "g1", "name": "Alpha"},
    {"id": "g2", "name": "Beta"},
    {"id": "g3", "name": "Gone"},
]
_GUILD_CHANNELS = {
    "g1": [
        {"id": "c-text", "type": 0, "name": "general"},
        {"id": "c-news", "type": 5, "name": "news"},
        {"id": "c-voice", "type": 2, "name": "voice"},
        {"id": "c-cat", "type": 4, "name": "category"},
        {"id": "c-thread", "type": 11, "name": "a-thread", "parent_id": "c-text"},
    ],
    "g2": [{"id": "c-b", "type": 0, "name": "random"}],
}
_CHANNEL_OBJECTS = {
    "c-text": {"id": "c-text", "type": 0, "name": "general", "guild_id": "g1"},
    "c-news": {"id": "c-news", "type": 5, "name": "news", "guild_id": "g1"},
    "th-1": {"id": "th-1", "type": 11, "name": "a-thread", "guild_id": "g1", "parent_id": "c-text"},
    "dm-1": {"id": "dm-1", "type": 1},
    "gdm-1": {"id": "gdm-1", "type": 3, "name": None},
}


def _listing_client(calls: list[str]) -> tuple[DiscordClient, _AccountState, RestClient]:
    async def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/api/v10")
        calls.append(path)
        if path == "/users/@me/guilds":
            return httpx.Response(200, json=_GUILDS)
        if path.startswith("/guilds/"):
            guild_id = path.split("/")[2]
            if guild_id == "g3":
                return httpx.Response(403, json={"message": "Missing Access"})
            return httpx.Response(200, json=_GUILD_CHANNELS[guild_id])
        if path.startswith("/channels/"):
            body = _CHANNEL_OBJECTS.get(path.rsplit("/", 1)[-1])
            return httpx.Response(200, json=body) if body else httpx.Response(404, json={})
        return httpx.Response(404, json={})

    state = _AccountState(bot_user_id=BOT_ID)
    rest = RestClient(
        "tok", base_url="https://discord.test/api/v10", transport=httpx.MockTransport(handler)
    )
    return (
        DiscordClient(gw=None, rest=rest, task=None, account_id="acc-1", state=state),
        state,
        rest,
    )  # type: ignore[arg-type]


async def test_list_channels_filters_types_groups_by_server_and_upserts(isolated_db):
    """AC1: text (0) and announcement (5) only, each with its server name; a server whose
    channels cannot be read (403) is skipped, the others kept; the directory is upserted."""
    from the_one.db.connection import get_connection
    from the_one.db.repositories import ConnectorDirectoryRepository

    calls: list[str] = []
    client, state, rest = _listing_client(calls)
    try:
        options = await client.list_channels()
    finally:
        await rest.aclose()
    assert [(o.channel_id, o.name, o.group, o.kind, o.parent_id) for o in options] == [
        ("c-text", "general", "Alpha", "channel", None),
        ("c-news", "news", "Alpha", "channel", None),
        ("c-b", "random", "Beta", "channel", None),
    ]
    assert calls == [
        "/users/@me/guilds",
        "/guilds/g1/channels",
        "/guilds/g2/channels",
        "/guilds/g3/channels",
    ]
    assert state.guild_names == {"g1": "Alpha", "g2": "Beta", "g3": "Gone"}
    repo = ConnectorDirectoryRepository(await get_connection())
    row = await repo.get("acc-1", "channel", "c-news")
    assert (row.display_name, row.group_name) == ("news", "Alpha")
    assert (await repo.get("acc-1", "channel", "c-b")).group_name == "Beta"
    assert await repo.get("acc-1", "channel", "c-voice") is None
    assert await repo.get("acc-1", "channel", "c-thread") is None


async def test_list_channels_with_no_guilds_is_empty():
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[])

    rest = RestClient(
        "tok", base_url="https://discord.test/api/v10", transport=httpx.MockTransport(handler)
    )
    client = DiscordClient(gw=None, rest=rest, task=None, account_id="acc-1")  # type: ignore[arg-type]
    try:
        assert await client.list_channels() == []
    finally:
        await rest.aclose()


async def test_list_channels_raises_when_the_guild_list_itself_fails():
    from the_one.connectors.discord._rest import DiscordRestError

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"message": "401: Unauthorized"})

    rest = RestClient(
        "tok", base_url="https://discord.test/api/v10", transport=httpx.MockTransport(handler)
    )
    client = DiscordClient(gw=None, rest=rest, task=None, account_id="acc-1")  # type: ignore[arg-type]
    try:
        with pytest.raises(DiscordRestError) as exc:
            await client.list_channels()
    finally:
        await rest.aclose()
    assert exc.value.status == 401


async def test_describe_channel_kinds_caches_and_directory(isolated_db):
    """AC2: a channel gets its server name (from list_channels' cache; None when unknown), a
    thread its parent, a DM or group DM kind 'dm'; type and parent caches are filled so a pasted
    thread routes inbound; channels and threads are upserted (threads with parent_id)."""
    from the_one.db.connection import get_connection
    from the_one.db.repositories import ConnectorDirectoryRepository

    calls: list[str] = []
    client, state, rest = _listing_client(calls)
    try:
        before = await client.describe_channel("c-text")
        assert (before.kind, before.name, before.group) == ("channel", "general", None)
        await client.list_channels()  # fills the guild-name cache
        channel = await client.describe_channel("c-news")
        thread = await client.describe_channel("th-1")
        dm = await client.describe_channel("dm-1")
        group_dm = await client.describe_channel("gdm-1")
    finally:
        await rest.aclose()
    assert (channel.kind, channel.name, channel.group) == ("channel", "news", "Alpha")
    assert (thread.kind, thread.name, thread.group, thread.parent_id) == (
        "thread",
        "a-thread",
        "Alpha",
        "c-text",
    )
    assert dm.kind == "dm" and group_dm.kind == "dm"
    assert state.channel_type_cache["th-1"] == 11 and state.channel_type_cache["c-news"] == 5
    assert state.channel_parent_cache == {"th-1": "c-text"}
    repo = ConnectorDirectoryRepository(await get_connection())
    t = await repo.get("acc-1", "channel", "th-1")
    assert (t.display_name, t.parent_id, t.thread_id, t.group_name) == (
        "a-thread",
        "c-text",
        "th-1",
        "Alpha",
    )
    assert (await repo.get("acc-1", "channel", "c-news")).group_name == "Alpha"
    assert await repo.get("acc-1", "channel", "dm-1") is None
    assert await repo.get("acc-1", "channel", "gdm-1") is None


async def test_a_described_thread_then_routes_inbound_as_its_parent(isolated_db):
    """AC2: describe_channel fills the same caches inbound translation reads."""
    from the_one.connectors.discord.plugin import _translate_message_create

    client, state, rest = _listing_client([])
    try:
        await client.describe_channel("th-1")
        envelope = await _translate_message_create(
            state,
            rest,
            {
                "channel_id": "th-1",
                "content": "x",
                "author": {"id": "peer-9", "username": "Dana"},
                "mentions": [],
            },
            "acc-1",
        )
    finally:
        await rest.aclose()
    assert (envelope.channel_id, envelope.thread_id) == ("c-text", "th-1")


async def test_a_thread_whose_parent_is_unknown_is_emitted_as_itself(isolated_db):
    """DD3 edge: ``get_channel`` gave no ``parent_id`` -- emit as today (the thread as the
    channel); it simply has no row and drops downstream."""
    from the_one.connectors.discord.plugin import _translate_message_create

    state = _AccountState(bot_user_id=BOT_ID)
    rest = RestClient(
        "tok",
        base_url="https://discord.test/api/v10",
        transport=httpx.MockTransport(_channel_type_and_name_handler),
    )
    try:
        envelope = await _translate_message_create(
            state,
            rest,
            {
                "channel_id": "orphan-thread",
                "content": "hi",
                "author": {"id": "peer-9", "username": "Dana"},
                "mentions": [],
            },
            "acc-1",
        )
    finally:
        await rest.aclose()
    assert envelope is not None
    assert (envelope.channel_id, envelope.thread_id) == ("orphan-thread", "orphan-thread")


async def test_send_and_history_post_to_the_thread_when_thread_id_is_set():
    """DD3: ``_resolve_channel_id`` returns ``thread_id`` when set (it feeds send,
    send_visual and history); a plain channel target keeps its channel id."""
    from the_one.connectors.base import ChannelTarget
    from the_one.connectors.discord.plugin import DiscordClient

    client = DiscordClient(gw=None, rest=None, task=None, account_id="acc-1")  # type: ignore[arg-type]
    assert await client._resolve_channel_id(ChannelTarget("acc-1", "parent", "th-1")) == "th-1"
    assert await client._resolve_channel_id(ChannelTarget("acc-1", "parent", None)) == "parent"
    assert await client._resolve_channel_id(ChannelTarget("acc-1", "th-1", "th-1")) == "th-1"


async def test_dm_channel_carries_no_name_and_is_not_captured(isolated_db):
    """A DM/group-DM ``Get Channel`` response carries no 'name' -- the
    upsert is skipped (never an empty-string name in the directory), so a
    DM never gets a channel-kind directory row (its peer is recorded
    separately, by ``dispatch_inbound``'s peer hook)."""
    from the_one.connectors.discord.plugin import _translate_message_create
    from the_one.db.connection import get_connection
    from the_one.db.repositories import ConnectorDirectoryRepository

    state = _AccountState(bot_user_id=BOT_ID)
    rest = RestClient(
        "tok",
        base_url="https://discord.test/api/v10",
        transport=httpx.MockTransport(_channel_type_and_name_handler),
    )
    try:
        envelope = await _translate_message_create(
            state,
            rest,
            {
                "channel_id": "dm-channel-1",
                "content": "hello dm",
                "author": {"id": "peer-1", "username": "Alice"},
                "mentions": [],
            },
            "acc-1",
        )
        assert envelope is not None
        assert envelope.is_dm is True
    finally:
        await rest.aclose()

    conn = await get_connection()
    entry = await ConnectorDirectoryRepository(conn).get("acc-1", "channel", "dm-channel-1")
    assert entry is None


async def test_group_dm_channel_carries_null_name_and_is_not_captured(isolated_db):
    """Squawk 0040: a group DM (channel ``type=3``) is a distinct shape
    from a 1:1 DM -- its ``Get Channel`` response carries a "name" key
    that is present but ``null`` (rather than omitted) when the group has
    not been given a custom name. ``channel.get("name")`` yields ``None``
    either way, so it hits the same falsy-name skip as a 1:1 DM: no
    channel-directory row, and never an empty-string name (leg 1's
    invariant). Pinning this as a decision, not an accident."""
    from the_one.connectors.discord.plugin import _translate_message_create
    from the_one.db.connection import get_connection
    from the_one.db.repositories import ConnectorDirectoryRepository

    state = _AccountState(bot_user_id=BOT_ID)
    rest = RestClient(
        "tok",
        base_url="https://discord.test/api/v10",
        transport=httpx.MockTransport(_channel_type_and_name_handler),
    )
    try:
        envelope = await _translate_message_create(
            state,
            rest,
            {
                "channel_id": "group-dm-channel-1",
                "content": "hello group",
                "author": {"id": "peer-1", "username": "Alice"},
                "mentions": [],
            },
            "acc-1",
        )
        assert envelope is not None
        assert envelope.is_dm is True
    finally:
        await rest.aclose()

    conn = await get_connection()
    entry = await ConnectorDirectoryRepository(conn).get("acc-1", "channel", "group-dm-channel-1")
    assert entry is None


async def test_channel_name_captured_once_per_process_lifetime_not_on_every_message(
    isolated_db,
):
    """AC-5's honesty contract: the upsert only fires on a
    ``channel_type_cache`` MISS, so a channel's name is captured AT MOST
    ONCE per process lifetime -- a second message in the same channel
    does not re-fetch or re-observe a renamed value. The cache
    deliberately survives reconnects (``_AccountState``'s documented
    contract); a rename is observed only after a process restart."""
    from the_one.connectors.discord.plugin import _translate_message_create
    from the_one.db.connection import get_connection
    from the_one.db.repositories import ConnectorDirectoryRepository

    call_count = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return httpx.Response(
            200, json={"id": "guild-text-1", "type": 0, "name": f"name-at-call-{call_count}"}
        )

    state = _AccountState(bot_user_id=BOT_ID)
    rest = RestClient(
        "tok", base_url="https://discord.test/api/v10", transport=httpx.MockTransport(handler)
    )
    d = {
        "channel_id": "guild-text-1",
        "content": "hi",
        "author": {"id": "peer-9", "username": "Dana"},
        "mentions": [],
    }
    try:
        await _translate_message_create(state, rest, d, "acc-1")
        await _translate_message_create(state, rest, dict(d, content="hi again"), "acc-1")
    finally:
        await rest.aclose()

    assert call_count == 1  # cache hit on the second message -- no re-fetch

    conn = await get_connection()
    entry = await ConnectorDirectoryRepository(conn).get("acc-1", "channel", "guild-text-1")
    assert entry.display_name == "name-at-call-1"


async def test_connect_keeps_no_paired_peer_snapshot(tmp_path: Path):
    """Sortie 24 DD1: ``connect()`` takes no ``paired_peers`` (the database is read per
    message by ``dispatch_inbound``) and the account state holds none."""
    import inspect

    async def gw_handler(session):
        await session.send_hello(heartbeat_interval_ms=10_000)
        await session.recv_json(timeout=5)
        await session.send_ready(session_id="s1", resume_gateway_url="ws://ignored")
        await asyncio.sleep(0.3)

    gw = FakeGateway(gw_handler)
    url = await gw.start()
    plugin = DiscordPlugin(gateway_url=url)
    encryptor = get_encryptor(tmp_path)
    account = Connector(
        id="acc-1",
        name="Test Discord",
        type="discord",
        secrets={"token": "tok"},
    )
    client = await plugin.connect(account, encryptor, lambda _e: asyncio.sleep(0))
    try:
        assert "paired_peers" not in inspect.signature(plugin.connect).parameters
        assert not hasattr(plugin._state_for(account.id), "paired_peers")
    finally:
        await plugin.disconnect(client)
        await gw.stop()


# ── AC-8: Protocol conformance ───────────────────────────────────────────


def test_discord_plugin_satisfies_connector_plugin_protocol():
    assert isinstance(DiscordPlugin(), ConnectorPlugin)


async def test_discord_client_satisfies_connector_client_protocol_and_history_hook(
    tmp_path: Path,
):
    async def gw_handler(session):
        await session.send_hello(heartbeat_interval_ms=10_000)
        await session.recv_json(timeout=5)
        await session.send_ready(session_id="s1", resume_gateway_url="ws://ignored")
        await asyncio.sleep(0.3)

    async def rest_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v10/channels/c1/messages"
        return httpx.Response(
            200,
            json=[
                {
                    "id": "m1",
                    "content": "hey",
                    "timestamp": "2026-01-01T00:00:00Z",
                    "author": {"id": "peer-1", "username": "Alice"},
                }
            ],
        )

    gw = FakeGateway(gw_handler)
    url = await gw.start()
    plugin = DiscordPlugin(gateway_url=url, rest_transport=httpx.MockTransport(rest_handler))
    encryptor = get_encryptor(tmp_path)
    client = await plugin.connect(_account(), encryptor, lambda _e: asyncio.sleep(0))
    try:
        assert isinstance(client, ConnectorClient)
        assert isinstance(client, DiscordClient)
        assert client.is_alive() is True

        from the_one.connectors.base import ChannelTarget

        history = await client.history(ChannelTarget(connector_id="acc-1", channel_id="c1"), 10)
        assert len(history) == 1
        assert history[0].peer_name == "Alice"
        assert history[0].content == "hey"
    finally:
        await plugin.disconnect(client)
        await gw.stop()


async def test_disconnect_is_idempotent(tmp_path: Path):
    async def gw_handler(session):
        await session.send_hello(heartbeat_interval_ms=10_000)
        await session.recv_json(timeout=5)
        await session.send_ready(session_id="s1", resume_gateway_url="ws://ignored")
        await asyncio.sleep(0.3)

    gw = FakeGateway(gw_handler)
    url = await gw.start()
    plugin = DiscordPlugin(gateway_url=url)
    encryptor = get_encryptor(tmp_path)
    client = await plugin.connect(_account(), encryptor, lambda _e: asyncio.sleep(0))
    try:
        await plugin.disconnect(client)
        await plugin.disconnect(client)  # must not raise
    finally:
        await gw.stop()


async def test_doctor_ok_when_gateway_connected(tmp_path: Path):
    async def gw_handler(session):
        await session.send_hello(heartbeat_interval_ms=10_000)
        await session.recv_json(timeout=5)
        await session.send_ready(session_id="s1", resume_gateway_url="ws://ignored")
        await asyncio.sleep(0.3)

    async def rest_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"id": BOT_ID, "username": "TestBot"})

    gw = FakeGateway(gw_handler)
    url = await gw.start()
    plugin = DiscordPlugin(gateway_url=url, rest_transport=httpx.MockTransport(rest_handler))
    encryptor = get_encryptor(tmp_path)
    account = _account()
    client = await plugin.connect(account, encryptor, lambda _e: asyncio.sleep(0))
    try:
        report = await plugin.doctor(account, encryptor)
        assert report.status == "ok"
        assert report.details["gateway_connected"] is True
    finally:
        await plugin.disconnect(client)
        await gw.stop()


async def test_doctor_degraded_when_rest_ok_but_not_connected(tmp_path: Path):
    async def rest_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"id": BOT_ID, "username": "TestBot"})

    plugin = DiscordPlugin(rest_transport=httpx.MockTransport(rest_handler))
    encryptor = get_encryptor(tmp_path)
    report = await plugin.doctor(_account(), encryptor)
    assert report.status == "degraded"


async def test_doctor_failed_on_bad_token(tmp_path: Path):
    async def rest_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text="unauthorized")

    plugin = DiscordPlugin(rest_transport=httpx.MockTransport(rest_handler))
    encryptor = get_encryptor(tmp_path)
    report = await plugin.doctor(_account(), encryptor)
    assert report.status == "failed"


async def test_doctor_short_circuits_on_failure_marker_without_a_rest_call(tmp_path: Path):
    async def rest_handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("doctor must short-circuit before making a REST call")

    plugin = DiscordPlugin(rest_transport=httpx.MockTransport(rest_handler))
    account = _account()
    plugin._state_for(account.id).failure = "discord gateway closed with permanent code 4004"
    encryptor = get_encryptor(tmp_path)
    report = await plugin.doctor(account, encryptor)
    assert report.status == "failed"
    assert "4004" in report.message


# ── AC-4/AC-5: close-code policy through ConnectorManager ───────────────


async def test_manager_stops_retrying_on_permanent_close(tmp_path: Path):
    async def handler(session):
        await session.send_hello(heartbeat_interval_ms=10_000)
        await session.recv_json(timeout=5)
        await session.close_with_code(4004, "bad token")

    gw = FakeGateway(handler)
    url = await gw.start()
    plugin = DiscordPlugin(gateway_url=url)
    registry.register_for_test("discord", plugin)
    encryptor = get_encryptor(tmp_path)
    mgr = ConnectorManager(poll_interval=0.01, backoff_base=0.01, backoff_max=0.02)
    account = _account(token="bad")
    try:
        mgr.start(account, encryptor)
        listener_task = mgr._listeners[account.id].task
        await asyncio.wait_for(listener_task, timeout=5)
        assert listener_task.done()
        state = plugin._state_for(account.id)
        assert state.failure is not None
        report = await plugin.doctor(account, encryptor)
        assert report.status == "failed"
    finally:
        await mgr.drain()
        await gw.stop()


async def test_manager_keeps_backing_off_on_ordinary_connect_failure(tmp_path: Path):
    # Nothing listens on this port — an ordinary, non-permanent connect failure.
    plugin = DiscordPlugin(gateway_url="ws://127.0.0.1:1")
    registry.register_for_test("discord", plugin)
    encryptor = get_encryptor(tmp_path)
    mgr = ConnectorManager(poll_interval=0.01, backoff_base=0.01, backoff_max=0.02)
    account = _account(account_id="acc-2")
    try:
        mgr.start(account, encryptor)
        await asyncio.sleep(0.2)
        listener_task = mgr._listeners[account.id].task
        assert not listener_task.done()  # still backing off, unlike the permanent-failure case
    finally:
        await mgr.drain()


# ── AC-9: production registration ────────────────────────────────────────


@pytest.fixture
def _isolated_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from the_one.config import settings
    from the_one.db import connection as db_connection

    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(db_connection, "_connection", None)
    yield tmp_path
    monkeypatch.setattr(db_connection, "_connection", None)


@pytest.mark.usefixtures("reset_lifespan_singletons")
async def test_lifespan_registers_discord_unconditionally(_isolated_data_dir):
    from the_one.interfaces.web.app import app, lifespan

    async with lifespan(app):
        assert registry.get_plugin("discord") is not None

    assert registry.get_plugin("discord") is None


@pytest.mark.usefixtures("reset_lifespan_singletons")
async def test_lifespan_registers_discord_across_two_cycles(_isolated_data_dir):
    from the_one.interfaces.web.app import app, lifespan

    async with lifespan(app):
        assert registry.get_plugin("discord") is not None
    assert registry.get_plugin("discord") is None

    async with lifespan(app):
        assert registry.get_plugin("discord") is not None
    assert registry.get_plugin("discord") is None
