"""Shared apparatus for tests that run the real Discord and Telegram plugins against
``scripts/fake_platforms.py`` in-process (M35 F3 L5, moved here in Sortie 23 leg 2 so
``test_fake_platforms.py`` and ``test_connector_channel_options.py`` share it without importing
each other)."""

from __future__ import annotations

import asyncio
import contextlib
import importlib.util
from pathlib import Path

import httpx

from the_one.connectors.discord.plugin import DiscordPlugin
from the_one.connectors.telegram.plugin import TelegramPlugin
from the_one.db.models import Connector
from the_one.encryption import get_encryptor

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "fake_platforms.py"
TOKEN = "123456:SECRET-TOKEN-ABC"
_spec = importlib.util.spec_from_file_location("fake_platforms", SCRIPT)
fake_platforms = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fake_platforms)


class Running:
    def __init__(self, base: str, app, http: httpx.AsyncClient) -> None:
        self.base = base
        self.state = app.state.fake
        self.http = http

    async def received(self) -> list[dict]:
        return (await self.http.get("/_control/received")).json()["records"]

    async def post(self, path: str, body: dict) -> httpx.Response:
        return await self.http.post(path, json=body)

    async def fail_next(self, count=1, status=413, kind="upload") -> None:
        r = await self.post("/_control/fail-next", {"count": count, "status": status, "kind": kind})
        assert r.status_code == 200


async def start_fake(save_dir=None, heartbeat_ms=30000):
    import uvicorn

    app = fake_platforms.create_app(save_dir, heartbeat_ms)
    server = uvicorn.Server(
        uvicorn.Config(
            app, host="127.0.0.1", port=0, log_level="warning", timeout_graceful_shutdown=1
        )
    )
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    http = httpx.AsyncClient(base_url=base, timeout=10)
    return Running(base, app, http), server, task


def discord_account(connector_id: str = "d-1") -> Connector:
    return Connector(id=connector_id, name="D", type="discord", secrets={"token": "dtok"})


def telegram_account(connector_id: str = "t-1") -> Connector:
    return Connector(id=connector_id, name="T", type="telegram", secrets={"token": TOKEN})


@contextlib.asynccontextmanager
async def discord_client(fake: Running, tmp_path: Path, connector_id: str = "d-1"):
    inbound: list = []

    async def on_inbound(env):
        inbound.append(env)

    plugin = DiscordPlugin(
        rest_base_url=f"{fake.base}/discord/api/v10",
        gateway_url=f"ws://{fake.base.removeprefix('http://')}/discord/gateway",
    )
    client = await asyncio.wait_for(
        plugin.connect(discord_account(connector_id), get_encryptor(tmp_path), on_inbound), 10
    )
    try:
        yield client, inbound
    finally:
        await plugin.disconnect(client)


@contextlib.asynccontextmanager
async def telegram_client(fake: Running, tmp_path: Path, connector_id: str = "t-1"):
    inbound: list = []

    async def on_inbound(env):
        inbound.append(env)

    plugin = TelegramPlugin(base_url=f"{fake.base}/telegram")
    client = await asyncio.wait_for(
        plugin.connect(telegram_account(connector_id), get_encryptor(tmp_path), on_inbound), 10
    )
    try:
        yield client, inbound
    finally:
        await plugin.disconnect(client)
