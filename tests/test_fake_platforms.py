"""scripts/fake_platforms.py (M35 F3 L5): the real Discord and Telegram plugins run in-process
against the fake, and the fake's records, failures, save dir and privacy rules are proved."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from pathlib import Path

import pytest

from tests._fake_platforms_world import (
    TOKEN,
    discord_client,
    fake_platforms,
    telegram_client,
)
from tests._fake_platforms_world import start_fake as _start
from the_one.connectors import registry
from the_one.connectors.base import OutboundImage, PeerTarget, VisualUploadError
from the_one.visuals import chart_image
from the_one.visuals.chart_spec import parse_chart


@pytest.fixture(autouse=True)
def _reset_registry():
    registry.clear_for_test()
    yield
    registry.clear_for_test()


@pytest.fixture
async def fake():
    running, server, task = await _start()
    try:
        yield running
    finally:
        await running.http.aclose()
        server.should_exit = True
        await asyncio.wait_for(task, 10)


def _images(n: int = 2) -> list[OutboundImage]:
    out = []
    for i in range(n):
        spec = parse_chart(
            json.dumps(
                {
                    "type": "bar",
                    "title": f"Chart {i + 1}",
                    "x": {"values": ["A", "B", "C"]},
                    "series": [{"values": [1 + i, 3, 2]}],
                }
            )
        )
        rendered = chart_image.render_png(spec)
        out.append(
            OutboundImage(
                filename=f"chart-{i + 1}.png",
                data=rendered.data,
                title=f"Chart {i + 1}",
                width=rendered.width,
                height=rendered.height,
                fallback=f"```chart\nsource {i + 1}\n```",
            )
        )
    return out


async def _until(predicate, timeout=5.0):
    loop = asyncio.get_running_loop()
    end = loop.time() + timeout
    while loop.time() < end:
        if predicate():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("condition not met in time")


# ── AC1: Discord round trip ─────────────────────────────────────────────


async def test_discord_round_trip(fake, tmp_path):
    async with discord_client(fake, tmp_path) as (client, inbound):
        r = await fake.post(
            "/_control/discord/inject",
            {"author_id": "42", "author_name": "Ann", "content": "hello bot"},
        )
        assert r.status_code == 200
        await _until(lambda: inbound)
        env = inbound[0]
        assert env.is_dm is True and env.peer_id == "42" and env.text == "hello bot"
        await client.send(PeerTarget(connector_id="d-1", peer_id="42"), "hi back")
    recs = [r for r in await fake.received() if r["platform"] == "discord"]
    sent = [r for r in recs if r["json"] and r["json"].get("content") == "hi back"]
    assert len(sent) == 1
    assert sent[0]["method"].startswith("POST /channels/")
    assert sent[0]["method"].endswith("/messages")


async def test_discord_inject_without_a_client_is_409(fake):
    r = await fake.post("/_control/discord/inject", {"author_id": "1", "content": "x"})
    assert r.status_code == 409 and r.json() == {"error": "no gateway client"}


# ── AC2: Discord multipart ──────────────────────────────────────────────


async def test_discord_multipart_records_two_files(fake, tmp_path):
    images = _images(2)
    target = PeerTarget(connector_id="d-1", peer_id="42")
    async with discord_client(fake, tmp_path) as (client, _inbound):
        await client.send_visual(target, "see charts", images)
    (rec,) = [r for r in await fake.received() if r["files"]]
    payload = json.loads(rec["fields"]["payload_json"])
    assert payload["content"] == "see charts"
    assert [a["description"] for a in payload["attachments"]] == ["Chart 1", "Chart 2"]
    assert [a["filename"] for a in payload["attachments"]] == ["chart-1.png", "chart-2.png"]
    assert [f["name"] for f in rec["files"]] == ["files[0]", "files[1]"]
    for f, img in zip(rec["files"], images, strict=True):
        assert f["content_type"] == "image/png"
        assert f["size"] == len(img.data)
        assert f["sha256"] == hashlib.sha256(img.data).hexdigest()
        assert f["png"] == {"width": img.width, "height": img.height}
    assert "payload_json" not in [f["name"] for f in rec["files"]]


# ── AC3: Discord heartbeat ──────────────────────────────────────────────


async def test_discord_stays_connected_through_heartbeats(tmp_path):
    running, server, task = await _start(heartbeat_ms=100)
    try:
        async with discord_client(running, tmp_path) as (client, _inbound):
            sock = running.state.sockets[0]
            await asyncio.sleep(0.9)  # at least 5 intervals with jitter
            assert client.is_alive()
            assert running.state.sockets == [sock]
    finally:
        await running.http.aclose()
        server.should_exit = True
        await asyncio.wait_for(task, 10)


async def test_resume_gets_invalid_session(fake):
    from websockets.asyncio.client import connect

    async with connect(f"ws://{fake.base.removeprefix('http://')}/discord/gateway/") as ws:
        assert json.loads(await ws.recv())["op"] == 10
        await ws.send(json.dumps({"op": 6, "d": {}}))
        assert json.loads(await ws.recv()) == {"op": 9, "d": False}


# ── AC4: Telegram round trip ────────────────────────────────────────────


async def test_telegram_round_trip_and_no_redelivery(fake, tmp_path):
    images = _images(2)
    async with telegram_client(fake, tmp_path) as (client, inbound):
        await asyncio.sleep(0.2)  # the next poll is now held
        loop = asyncio.get_running_loop()
        t0 = loop.time()
        r = await fake.post(
            "/_control/telegram/inject", {"from_id": 77, "text": "ping", "first_name": "Bo"}
        )
        update_id = r.json()["update_id"]
        await _until(lambda: inbound, timeout=2)
        assert loop.time() - t0 < 2
        assert inbound[0].peer_id == "77" and inbound[0].is_dm and inbound[0].text == "ping"
        await asyncio.sleep(0.5)  # the offset advanced: never redelivered
        assert len(inbound) == 1
        r = await fake.http.post(
            "/telegram/bot1:x/getUpdates", json={"offset": update_id + 1, "timeout": 0}
        )
        assert r.json()["result"] == []
        r = await fake.http.post(
            "/telegram/bot1:x/getUpdates", json={"offset": update_id, "timeout": 0}
        )
        assert len(r.json()["result"]) == 1  # not deleted, as the real API
        await client.send_visual(PeerTarget(connector_id="t-1", peer_id="77"), "look", images)
    recs = await fake.received()
    assert [r["method"] for r in recs] == ["sendMessage", "sendPhoto", "sendPhoto"]
    assert recs[0]["json"]["chat_id"] == "77"
    for rec, img in zip(recs[1:], images, strict=True):
        assert rec["fields"]["chat_id"] == "77"
        assert rec["fields"]["caption"]
        (f,) = rec["files"]
        assert f["name"] == "photo" and f["png"] == {"width": img.width, "height": img.height}
        assert f["sha256"] == hashlib.sha256(img.data).hexdigest()


# ── AC5: fail-next ──────────────────────────────────────────────────────


async def test_fail_next_upload_discord(fake, tmp_path):
    target = PeerTarget(connector_id="d-1", peer_id="42")
    async with discord_client(fake, tmp_path) as (client, _inbound):
        await fake.fail_next(count=1, status=413, kind="upload")
        # a JSON send is not an upload: it is not failed and does not consume the failure
        await client.send(target, "plain")
        with pytest.raises(VisualUploadError):
            await client.send_visual(target, "charts", _images(1))
        await client.send(target, "after")
    recs = [r for r in await fake.received() if r["platform"] == "discord"]
    by = [(bool(r["files"]), r["status"]) for r in recs]
    assert by == [(False, 200), (True, 413), (False, 200)]


async def test_fail_next_500_discord_is_not_retried(fake, tmp_path):
    async with discord_client(fake, tmp_path) as (client, _inbound):
        await fake.fail_next(count=1, status=500, kind="upload")
        with pytest.raises(Exception) as info:
            await client.send_visual(PeerTarget(connector_id="d-1", peer_id="42"), "c", _images(1))
        assert not isinstance(info.value, VisualUploadError)
    posts = [r for r in await fake.received() if r["files"]]
    assert len(posts) == 1


async def test_fail_next_upload_telegram_falls_back_to_text(fake, tmp_path):
    images = _images(1)
    async with telegram_client(fake, tmp_path) as (client, _inbound):
        await fake.fail_next(count=1, status=413, kind="upload")
        await client.send_visual(PeerTarget(connector_id="t-1", peer_id="77"), "look", images)
    recs = await fake.received()
    assert [(r["method"], r["status"]) for r in recs] == [
        ("sendMessage", 200),
        ("sendPhoto", 413),
        ("sendMessage", 200),
    ]
    assert images[0].fallback.split("\n")[1] in json.dumps(recs[2]["json"])


async def test_fail_next_any_fails_json_and_429_carries_retry_after(fake):
    await fake.fail_next(count=1, status=429, kind="any")
    r = await fake.http.post(
        "/discord/api/v10/channels/9/messages", json={"content": "x"}, headers={}
    )
    assert r.status_code == 429 and r.json()["retry_after"] == 1
    await fake.fail_next(count=1, status=429, kind="any")
    r = await fake.http.post("/telegram/bot1:x/sendMessage", json={"chat_id": "1", "text": "x"})
    assert r.status_code == 429 and r.json()["parameters"] == {"retry_after": 1}
    r = await fake.http.post("/telegram/bot1:x/sendMessage", json={"chat_id": "1", "text": "x"})
    assert r.status_code == 200


async def test_unknown_telegram_method_is_404(fake):
    r = await fake.http.post("/telegram/bot1:x/nope", json={})
    assert r.status_code == 404 and r.json()["ok"] is False


# ── AC6: save dir and privacy ───────────────────────────────────────────


async def test_save_dir_writes_the_bytes_and_received_has_none(tmp_path):
    save = tmp_path / "saved"
    running, server, task = await _start(save_dir=save)
    try:
        images = _images(2)
        async with discord_client(running, tmp_path) as (client, _i):
            await client.send_visual(PeerTarget(connector_id="d-1", peer_id="42"), "c", images)
        async with telegram_client(running, tmp_path) as (tclient, _ti):
            await tclient.send_visual(PeerTarget(connector_id="t-1", peer_id="7"), "c", images[:1])
        recs = await running.received()
        discord_rec = next(r for r in recs if r["platform"] == "discord" and r["files"])
        for f, img in zip(discord_rec["files"], images, strict=True):
            name = f"{discord_rec['seq']:04d}-files_{f['name'][6]}_-{f['filename']}"
            assert (save / name).read_bytes() == img.data
        photo = next(r for r in recs if r["method"] == "sendPhoto")
        saved = save / f"{photo['seq']:04d}-photo-chart-1.png"
        assert saved.read_bytes() == images[0].data
        blob = json.dumps(recs)
        assert TOKEN not in blob and "SECRET-TOKEN" not in blob
        assert photo["path"] == "/bot<token>/sendPhoto"
        for img in images:
            assert "iVBOR" not in blob  # no base64 of a PNG
            assert img.data.hex() not in blob
        r = await running.http.post("/_control/reset")
        assert r.status_code == 200
        assert await running.received() == []
    finally:
        await running.http.aclose()
        server.should_exit = True
        await asyncio.wait_for(task, 10)


async def test_reset_keeps_telegram_update_ids_monotonic(fake, tmp_path):
    async with telegram_client(fake, tmp_path) as (_client, inbound):
        await asyncio.sleep(0.2)
        r = await fake.post("/_control/telegram/inject", {"from_id": 77, "text": "one"})
        first = r.json()["update_id"]
        await _until(lambda: len(inbound) == 1, timeout=2)
        await asyncio.sleep(0.3)  # the poll offset has advanced past the first update
        await fake.post("/_control/reset", {})
        r = await fake.post("/_control/telegram/inject", {"from_id": 77, "text": "two"})
        assert r.json()["update_id"] > first
        await _until(lambda: len(inbound) == 2, timeout=3)
        assert inbound[1].text == "two"


async def test_reset_keeps_live_sockets_and_polls(fake, tmp_path):
    async with discord_client(fake, tmp_path) as (_client, inbound):
        await fake.post("/_control/reset", {})
        r = await fake.post("/_control/discord/inject", {"author_id": "5", "content": "still"})
        assert r.status_code == 200
        await _until(lambda: inbound)


# ── Sortie 23 leg 2 AC7: the channel fixture, getChat and inject mentions ─


async def test_discord_guilds_and_guild_channels_fixture(fake):
    d = "/discord/api/v10"
    guilds = (await fake.http.get(f"{d}/users/@me/guilds")).json()
    assert [g["name"] for g in guilds] == ["Fake Guild Alpha", "Fake Guild Beta"]
    alpha = (await fake.http.get(f"{d}/guilds/{guilds[0]['id']}/channels")).json()
    assert sorted((c["name"], c["type"]) for c in alpha) == [
        ("announcements", 5),
        ("general", 0),
        ("voice-lounge", 2),  # present so the app's filtering is proved
    ]
    beta = (await fake.http.get(f"{d}/guilds/{guilds[1]['id']}/channels")).json()
    assert sorted(c["name"] for c in beta) == ["dev-chat", "random"]
    assert (await fake.http.get(f"{d}/guilds/1/channels")).status_code == 404


async def test_discord_channel_fixture_thread_unknown_and_dm(fake):
    d = "/discord/api/v10"
    thread = (await fake.http.get(f"{d}/channels/{fake_platforms.THREAD_PLANNING}")).json()
    assert thread["type"] == 11 and thread["parent_id"] == fake_platforms.CHANNEL_GENERAL
    assert thread["name"] == "release-planning"
    general = (await fake.http.get(f"{d}/channels/{fake_platforms.CHANNEL_GENERAL}")).json()
    assert general["guild_id"] == fake_platforms.GUILD_ALPHA and "parent_id" not in general
    # unknown ids keep today's answer, and the dm_ids branch stays
    assert (await fake.http.get(f"{d}/channels/555")).json() == {
        "id": "555",
        "type": 0,
        "name": "channel-555",
    }
    dm = (await fake.http.post(f"{d}/users/@me/channels", json={"recipient_id": "7"})).json()
    assert (await fake.http.get(f"{d}/channels/{dm['id']}")).json() == {"id": dm["id"], "type": 1}


async def test_fixture_is_static_across_reset_and_apps(fake):
    before = (list(fake_platforms.DISCORD_GUILDS), dict(fake_platforms.DISCORD_CHANNELS))
    assert (await fake.http.post("/_control/reset")).status_code == 200
    fake_platforms.create_app(None, 30000)  # building another app leaves the constants alone
    assert (list(fake_platforms.DISCORD_GUILDS), dict(fake_platforms.DISCORD_CHANNELS)) == before
    guilds = (await fake.http.get("/discord/api/v10/users/@me/guilds")).json()
    assert len(guilds) == 2


async def test_telegram_get_chat_fixture(fake):
    async def get_chat(chat_id):
        return await fake.http.post(f"/telegram/bot{TOKEN}/getChat", json={"chat_id": chat_id})

    sg = (await get_chat("-1001000000001")).json()["result"]
    assert (sg["type"], sg["title"], sg["id"]) == ("supergroup", "Fake Supergroup", -1001000000001)
    assert (await get_chat(-4000000002)).json()["result"]["title"] == "Fake Group"
    private = (await get_chat("42")).json()["result"]
    assert (private["type"], private["id"]) == ("private", 42) and "title" not in private
    missing = await get_chat("-100777")
    assert missing.status_code == 400 and missing.json()["ok"] is False
    assert [r for r in await fake.received() if "getChat" in r["method"]] == []  # a read


@pytest.mark.usefixtures("isolated_db")
async def test_real_discord_client_lists_the_fixture_and_describes_the_thread(fake, tmp_path):
    async with discord_client(fake, tmp_path) as (client, _inbound):
        options = await client.list_channels()
        by_name = {o.name: o for o in options}
        assert sorted(by_name) == ["announcements", "dev-chat", "general", "random"]
        assert by_name["general"].group == "Fake Guild Alpha"
        assert by_name["random"].group == "Fake Guild Beta"
        thread = await client.describe_channel(fake_platforms.THREAD_PLANNING)
        assert (thread.kind, thread.parent_id) == ("thread", fake_platforms.CHANNEL_GENERAL)


@pytest.mark.usefixtures("isolated_db")
async def test_inject_mentions_and_a_thread_message(fake, tmp_path):
    async with discord_client(fake, tmp_path) as (client, inbound):
        await client.describe_channel(fake_platforms.THREAD_PLANNING)
        plain = await fake.post(
            "/_control/discord/inject",
            {"author_id": "42", "channel_id": fake_platforms.CHANNEL_GENERAL, "content": "a"},
        )
        mention = await fake.post(
            "/_control/discord/inject",
            {
                "author_id": "42",
                "channel_id": fake_platforms.CHANNEL_GENERAL,
                "content": "b",
                "mentions": [fake_platforms.BOT_ID],
            },
        )
        in_thread = await fake.post(
            "/_control/discord/inject",
            {"author_id": "42", "channel_id": fake_platforms.THREAD_PLANNING, "content": "c"},
        )
        assert plain.status_code == mention.status_code == in_thread.status_code == 200
        await _until(lambda: len(inbound) == 3)
    a, b, c = inbound
    assert (a.mentions_bot, b.mentions_bot, c.mentions_bot) == (False, True, False)
    assert (a.channel_id, a.thread_id) == (fake_platforms.CHANNEL_GENERAL, None)
    # the thread's own id is the injected channel; the app routes it as its parent
    assert (c.channel_id, c.thread_id) == (
        fake_platforms.CHANNEL_GENERAL,
        fake_platforms.THREAD_PLANNING,
    )


# ── AC8: the app never imports the fake ─────────────────────────────────


def test_the_one_does_not_import_the_fake():
    root = Path(__file__).resolve().parent.parent / "the_one"
    for path in root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        # The Leg 6 seam module is ``fake_platforms_seam``; only the tool itself is banned.
        assert not re.search(r"\b(import|from)\s+(scripts\.)?fake_platforms\b", text), path
        assert "scripts/fake_platforms" not in text, path
