"""Telegram replies over 4,096 UTF-16 units go out as ordered parts (squawk 0464).

``TelegramClient.send`` / ``send_visual`` / ``send_visual_fallback`` against an
``httpx.MockTransport`` script; no network. The splitter is covered in
``tests/test_connector_text_split.py``."""

from __future__ import annotations

from unittest.mock import MagicMock

import httpx
import pytest

from the_one.connectors.base import ChannelTarget, OutboundImage
from the_one.connectors.telegram._api import TelegramApiClient, TelegramApiError
from the_one.connectors.telegram.plugin import TelegramClient, _AccountState
from the_one.connectors.text_split import utf16_len

CHANNEL = ChannelTarget(connector_id="c", channel_id="-100")
PNG = b"\x89PNG\r\n\x1a\n" + b"\r\n\x00Z" * 8


class Server:
    """Records each request as ``(method, json)``; ``refuse`` is a predicate on a sendMessage
    payload (1-based call number too) that answers 400 instead of 200."""

    def __init__(self, refuse=None):
        self.refuse = refuse
        self.calls: list[tuple[str, dict]] = []

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        import json

        await request.aread()
        method = request.url.path.rsplit("/", 1)[-1]
        ctype = request.headers["content-type"]
        payload = {} if ctype.startswith("multipart/") else json.loads(request.content)
        self.calls.append((method, payload))
        n = len(self.calls)
        if method == "sendMessage" and self.refuse and self.refuse(payload, n):
            return httpx.Response(400, json={"ok": False, "error_code": 400, "description": "no"})
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 100 + n}})

    def texts(self) -> list[dict]:
        return [p for m, p in self.calls if m == "sendMessage"]


def _client(server: Server) -> TelegramClient:
    api = TelegramApiClient(
        "tok", base_url="https://tg.test", transport=httpx.MockTransport(server)
    )
    return TelegramClient(_task=MagicMock(), _api=api, account_id="a", _state=_AccountState())


def _words(n_chars: int) -> str:
    out, i = [], 0
    while sum(len(w) + 1 for w in out) < n_chars:
        out.append(f"w{i:04d}")
        i += 1
    return " ".join(out)


async def test_at_or_under_cap_is_one_unchanged_html_call():
    server = Server()
    result = await _client(server).send(CHANNEL, "a" * 4096)
    assert len(server.texts()) == 1
    assert server.texts()[0]["text"] == "a" * 4096
    assert server.texts()[0]["parse_mode"] == "HTML"
    assert result.platform_message_id == "101"


async def test_over_cap_sends_ordered_parts_within_cap():
    text = _words(10000)
    server = Server()
    result = await _client(server).send(CHANNEL, text)
    sent = [p["text"] for p in server.texts()]
    assert len(sent) == 3
    assert all(utf16_len(t) <= 4096 for t in sent)
    assert " ".join(sent) == text
    assert result.platform_message_id == "101"


async def test_emoji_text_under_cap_in_code_points_still_splits():
    text = "\U0001f600" * 3000
    assert len(text) < 4096 < utf16_len(text)
    server = Server()
    await _client(server).send(CHANNEL, text)
    sent = [p["text"] for p in server.texts()]
    assert len(sent) == 2
    assert all(utf16_len(t) <= 4096 for t in sent)
    assert "".join(sent) == text


async def test_a_refused_part_gets_its_own_plain_text_retry():
    # call 2 is the second part's HTML attempt
    server = Server(refuse=lambda p, n: n == 2 and "parse_mode" in p)
    await _client(server).send(CHANNEL, _words(6000))
    texts = server.texts()
    assert len(texts) == 3  # p1 html, p2 html (refused), p2 plain
    assert "parse_mode" in texts[0] and "parse_mode" in texts[1]
    assert "parse_mode" not in texts[2]
    assert texts[2]["text"].startswith("w")  # the original part, unrendered


async def test_later_part_failure_raises_without_resending_earlier_parts():
    server = Server(refuse=lambda p, n: n >= 2)  # part 2: HTML and plain both refused
    with pytest.raises(TelegramApiError):
        await _client(server).send(CHANNEL, _words(6000))
    texts = server.texts()
    assert len(texts) == 3  # p1, p2 html, p2 plain; part one is never resent
    assert texts[0]["text"] != texts[1]["text"]


@pytest.mark.parametrize("blank", ["\n", " "])
async def test_blank_over_cap_text_does_not_raise_and_stays_within_cap(blank):
    server = Server()
    await _client(server).send(CHANNEL, blank * 4097)
    sent = [p["text"] for p in server.texts()]
    assert sent and all(utf16_len(t) <= 4096 for t in sent)


async def test_fallback_splits_too():
    server = Server()
    await _client(server).send_visual_fallback(CHANNEL, _words(6000))
    assert len(server.texts()) == 2


async def test_send_visual_sends_every_text_part_before_the_photos():
    server = Server()
    images = [
        OutboundImage(filename=f"c{i}.png", data=PNG, title="t", width=1, height=1, fallback="f")
        for i in range(2)
    ]
    await _client(server).send_visual(CHANNEL, _words(6000), images)
    assert [m for m, _ in server.calls] == ["sendMessage", "sendMessage", "sendPhoto", "sendPhoto"]
