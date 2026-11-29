"""Sortie 24 leg 1 (DD10): a bot's message from the fake platforms, through the real plugin and
``dispatch_inbound``, to a routed turn and to the reply cap. No agent factory is installed, so
"routed" is the squawk-0459 outcome line, not a model turn."""

from __future__ import annotations

import asyncio
import logging

import pytest

from tests._fake_platforms_world import TOKEN, fake_platforms, start_fake
from the_one.agent.config import AgentConfig
from the_one.config import settings
from the_one.connectors import registry
from the_one.connectors.bot_replies import BOT_REPLY_CAP
from the_one.connectors.discord.plugin import DiscordPlugin
from the_one.connectors.inbound import dispatch_inbound
from the_one.connectors.manager import ConnectorManager
from the_one.connectors.telegram.plugin import TelegramPlugin
from the_one.db.connection import get_connection
from the_one.db.connector_entries import ConnectorEntryRepository
from the_one.db.models import Connector
from the_one.db.repositories import ConnectorRepository, SQLiteAgentStore
from the_one.encryption import get_encryptor

LOGGER = "the_one.connectors.inbound"
DISCORD_BOT = "555000000000000001"
TELEGRAM_BOT = 777001


@pytest.fixture(autouse=True)
def _reset(caplog):
    caplog.set_level(logging.INFO, logger=LOGGER)
    registry.clear_for_test()
    yield
    registry.clear_for_test()


@pytest.fixture
async def fake():
    running, server, task = await start_fake()
    try:
        yield running
    finally:
        await running.http.aclose()
        server.should_exit = True
        await asyncio.wait_for(task, 10)


def _outcomes(caplog) -> list[str]:
    return [
        r.getMessage().split("outcome=", 1)[1]
        for r in caplog.records
        if r.name == LOGGER and "outcome=" in r.getMessage()
    ]


async def _until(caplog, count: int, timeout: float = 5.0) -> list[str]:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while len(_outcomes(caplog)) < count:
        if loop.time() > deadline:
            raise AssertionError(f"wanted {count} outcomes, got {_outcomes(caplog)}")
        await asyncio.sleep(0.02)
    return _outcomes(caplog)


async def _seed(connector_id: str, ctype: str) -> ConnectorEntryRepository:
    conn = await get_connection()
    await ConnectorRepository(conn, get_encryptor(settings.data_dir)).create(
        Connector(id=connector_id, name=connector_id, type=ctype, secrets={"token": TOKEN})
    )
    await SQLiteAgentStore(conn).save(AgentConfig(name="alpha"))
    return ConnectorEntryRepository(conn)


async def _bot_row(entries, connector_id: str, peer_id: str, agent: str | None = "alpha") -> None:
    await entries.conn.execute(
        "INSERT INTO connector_peers (connector_id, peer_id, agent_name, paired_at, is_bot) "
        "VALUES (?, ?, ?, 't', 1)",
        (connector_id, peer_id, agent),
    )
    await entries.conn.commit()


async def _connect(plugin, account, mgr):
    async def on_inbound(env):
        await dispatch_inbound(account.id, env, manager=mgr)

    return await asyncio.wait_for(
        plugin.connect(account, get_encryptor(settings.data_dir), on_inbound), 10
    )


@pytest.mark.usefixtures("isolated_db")
async def test_a_discord_bot_is_routed_only_when_added_and_is_capped(fake, caplog):
    entries = await _seed("d-1", "discord")
    await entries.add_channel("d-1", fake_platforms.CHANNEL_GENERAL, "alpha", always_listen=True)
    await _bot_row(entries, "d-1", DISCORD_BOT)
    plugin = DiscordPlugin(
        rest_base_url=f"{fake.base}/discord/api/v10",
        gateway_url=f"ws://{fake.base.removeprefix('http://')}/discord/gateway",
    )
    mgr = ConnectorManager()
    account = Connector(id="d-1", name="D", type="discord", secrets={"token": "dtok"})
    client = await _connect(plugin, account, mgr)
    inject = "/_control/discord/inject"
    general = fake_platforms.CHANNEL_GENERAL
    try:
        # A bot that was never added is dropped.
        await fake.post(
            inject,
            {"author_id": "555000000000000009", "author_bot": True, "channel_id": general}
            | {"content": "hi"},
        )
        assert (await _until(caplog, 1))[-1] == "dropped: unknown bot"
        # The added bot is routed to its agent; a person is routed without the marker.
        await fake.post(
            inject,
            {"author_id": DISCORD_BOT, "author_bot": True, "channel_id": general}
            | {"content": "hi"},
        )
        assert (await _until(caplog, 2))[-1] == "routed to alpha (bot)"
        await fake.post(inject, {"author_id": "42", "channel_id": general, "content": "hi"})
        assert (await _until(caplog, 3))[-1] == "routed to alpha"
        # The cap: the person reset the count, so five more are answered and the sixth is not.
        for _ in range(BOT_REPLY_CAP + 1):
            await fake.post(
                inject,
                {"author_id": DISCORD_BOT, "author_bot": True, "channel_id": general}
                | {"content": "again"},
            )
        outcomes = await _until(caplog, 3 + BOT_REPLY_CAP + 1)
        assert outcomes[3:] == ["routed to alpha (bot)"] * BOT_REPLY_CAP + [
            "dropped: bot reply cap (5)"
        ]
    finally:
        await plugin.disconnect(client)


@pytest.mark.usefixtures("isolated_db")
async def test_a_discord_reply_to_our_bot_counts_as_a_mention(fake, caplog):
    entries = await _seed("d-1", "discord")
    await entries.add_channel("d-1", fake_platforms.CHANNEL_GENERAL, "alpha", always_listen=False)
    await _bot_row(entries, "d-1", DISCORD_BOT)
    plugin = DiscordPlugin(
        rest_base_url=f"{fake.base}/discord/api/v10",
        gateway_url=f"ws://{fake.base.removeprefix('http://')}/discord/gateway",
    )
    client = await _connect(
        plugin,
        Connector(id="d-1", name="D", type="discord", secrets={"token": "dtok"}),
        ConnectorManager(),
    )
    base = {"author_id": DISCORD_BOT, "author_bot": True, "content": "re"}
    base["channel_id"] = fake_platforms.CHANNEL_GENERAL
    try:
        await fake.post("/_control/discord/inject", base)
        assert (await _until(caplog, 1))[-1] == "not mentioned (no reply) (bot)"
        await fake.post(
            "/_control/discord/inject",
            base | {"referenced_message_author_id": fake_platforms.BOT_ID},
        )
        assert (await _until(caplog, 2))[-1] == "routed to alpha (bot)"
    finally:
        await plugin.disconnect(client)


@pytest.mark.usefixtures("isolated_db")
async def test_a_telegram_bot_dm_reply_command_and_self_message(fake, caplog):
    assert fake_platforms.TELEGRAM_BOT_ID == int(TOKEN.split(":")[0])  # one identity
    entries = await _seed("t-1", "telegram")
    await entries.add_channel("t-1", "-55", "alpha", always_listen=False)
    await _bot_row(entries, "t-1", str(TELEGRAM_BOT))
    plugin = TelegramPlugin(base_url=f"{fake.base}/telegram")
    mgr = ConnectorManager()
    client = await _connect(
        plugin, Connector(id="t-1", name="T", type="telegram", secrets={"token": TOKEN}), mgr
    )
    inject = "/_control/telegram/inject"
    bot = {"from_id": TELEGRAM_BOT, "is_bot": True, "from_username": "otherbot"}
    group = {"chat_id": -55, "chat_type": "group"}
    try:
        await asyncio.sleep(0.2)  # the first poll is held
        await fake.post(inject, bot | {"text": "dm"})
        assert (await _until(caplog, 1))[-1] == "routed to alpha (bot)"
        await fake.post(inject, bot | group | {"text": "plain in a group"})
        assert (await _until(caplog, 2))[-1] == "not mentioned (no reply) (bot)"
        await fake.post(
            inject, bot | group | {"text": "a reply", "reply_to": fake_platforms.TELEGRAM_BOT_ID}
        )
        assert (await _until(caplog, 3))[-1] == "routed to alpha (bot)"
        await fake.post(inject, bot | group | {"text": "/status@FakeBot now"})
        assert (await _until(caplog, 4))[-1] == "routed to alpha (bot)"
        await fake.post(inject, bot | group | {"text": "/status@elsebot now"})
        assert (await _until(caplog, 5))[-1] == "not mentioned (no reply) (bot)"
        # Our own message never reaches dispatch (the plugin's explicit self drop).
        await fake.post(
            inject,
            {"from_id": fake_platforms.TELEGRAM_BOT_ID, "is_bot": True, "text": "echo"},
        )
        await asyncio.sleep(0.4)
        assert len(_outcomes(caplog)) == 5
        # The cap counts across the DM, a group reply and a command only per chat: the group
        # chat has had two answers, so three more are answered and the next is capped.
        for _ in range(3):
            await fake.post(inject, bot | group | {"text": "/s@FakeBot"})
        await _until(caplog, 8)
        await fake.post(inject, bot | group | {"text": "/s@FakeBot"})
        assert (await _until(caplog, 9))[-1] == "dropped: bot reply cap (5)"
    finally:
        await plugin.disconnect(client)


async def test_the_fake_getme_id_is_the_token_prefix():
    assert fake_platforms.TELEGRAM_BOT_ID == 123456
