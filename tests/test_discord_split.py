"""Discord replies over 2,000 characters go out as ordered parts (squawk 0463).

The client's ``send`` / ``send_visual`` / ``send_visual_fallback`` against
``httpx.MockTransport``; no network. The splitter itself is covered in
``tests/test_connector_text_split.py``."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import httpx
import pytest

from the_one.connectors.base import ChannelTarget, OutboundImage, VisualUploadError
from the_one.connectors.discord._rest import RestClient
from the_one.connectors.discord.plugin import _MAX_CONTENT as MAX_CONTENT
from the_one.connectors.discord.plugin import DiscordClient
from the_one.connectors.text_split import split_message

_BASE = "https://discord.test/api/v10"
CHANNEL = ChannelTarget(connector_id="c", channel_id="chan-1")
PNG = b"\x89PNG\r\n\x1a\n" + b"\r\n\x00A" * 10


class Recorder:
    """Records requests; each answers per its script entry (status int) or 200 with a new id."""

    def __init__(self, statuses=()):
        self.statuses = list(statuses)
        self.requests: list[httpx.Request] = []

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        await request.aread()
        self.requests.append(request)
        n = len(self.requests)
        status = self.statuses[n - 1] if n <= len(self.statuses) else 200
        body = {"id": f"m-{n}"} if status < 300 else {"message": "refused"}
        return httpx.Response(status, json=body)

    def json_contents(self) -> list[str]:
        return [json.loads(r.content)["content"] for r in self.requests]


def _client(statuses=()) -> tuple[DiscordClient, Recorder]:
    rec = Recorder(statuses)
    rest = RestClient("tok", base_url=_BASE, transport=httpx.MockTransport(rec))
    return DiscordClient(MagicMock(), rest, MagicMock(), "acc"), rec


def _images() -> list[OutboundImage]:
    return [
        OutboundImage(filename="chart-1.png", data=PNG, title="t", width=1, height=1, fallback="f")
    ]


def _words(n_chars: int) -> str:
    out, i = [], 0
    while sum(len(w) + 1 for w in out) < n_chars:
        out.append(f"w{i:04d}")
        i += 1
    return " ".join(out)


def _split(text: str) -> list[str]:
    return split_message(text, MAX_CONTENT)


async def test_send_short_is_one_unchanged_call():
    client, rec = _client()
    result = await client.send(CHANNEL, "hello")
    assert rec.json_contents() == ["hello"]
    assert result.platform_message_id == "m-1"


async def test_send_exactly_2000_is_one_call():
    client, rec = _client()
    await client.send(CHANNEL, "a" * 2000)
    assert rec.json_contents() == ["a" * 2000]


async def test_send_long_posts_ordered_parts_and_returns_first_id():
    text = "\n\n".join(f"para {i} " + _words(900) for i in range(5))
    client, rec = _client()
    result = await client.send(CHANNEL, text)
    sent = rec.json_contents()
    assert MAX_CONTENT == 2000
    assert len(sent) >= 3
    assert all(len(c) <= MAX_CONTENT for c in sent)
    assert sent == _split(text)
    assert result.platform_message_id == "m-1"


async def test_send_later_part_failure_raises_without_resend():
    from the_one.connectors.discord._rest import DiscordRestError

    client, rec = _client([200, 400])
    with pytest.raises(DiscordRestError):
        await client.send(CHANNEL, "a" * 5000)
    assert len(rec.requests) == 2  # no retry, no resend of part one


async def test_fallback_splits_with_clamped_posts():
    client, rec = _client()
    result = await client.send_visual_fallback(CHANNEL, "a" * 4500)
    sent = rec.json_contents()
    assert len(sent) == 3 and all(len(c) <= MAX_CONTENT for c in sent)
    assert "".join(sent) == "a" * 4500
    assert result.platform_message_id == "m-1"


async def test_send_visual_over_cap_attaches_images_once_on_first_part():
    text = _words(5000)
    client, rec = _client()
    result = await client.send_visual(CHANNEL, text, _images())
    parts = _split(text)
    assert len(rec.requests) == len(parts) >= 3
    multipart = [r for r in rec.requests if b"chart-1.png" in r.content]
    assert multipart == [rec.requests[0]]
    for req, part in zip(rec.requests[1:], parts[1:], strict=True):
        assert json.loads(req.content) == {"content": part}
    assert result.details == {"images_sent": 1, "images_failed": 0}
    assert result.platform_message_id == "m-1"


@pytest.mark.parametrize("blank", ["\n", " "])
async def test_blank_over_cap_text_does_not_raise_and_stays_within_cap(blank):
    client, rec = _client()
    await client.send(CHANNEL, blank * 2001)
    assert rec.requests and all(len(c) <= MAX_CONTENT for c in rec.json_contents())

    client, rec = _client()
    await client.send_visual(CHANNEL, blank * 2001, _images())
    assert rec.requests
    for req in rec.requests:
        if not req.headers["content-type"].startswith("multipart/"):
            assert len(json.loads(req.content)["content"]) <= MAX_CONTENT


async def test_send_with_blank_tail_posts_one_non_blank_message():
    client, rec = _client()
    await client.send(CHANNEL, "a" * 1999 + "\n  \n")
    sent = rec.json_contents()
    assert len(sent) == 1 and sent[0].strip()


async def test_send_visual_over_cap_4xx_posts_no_text():
    client, rec = _client([400])
    with pytest.raises(VisualUploadError):
        await client.send_visual(CHANNEL, _words(5000), _images())
    assert len(rec.requests) == 1  # nothing else posted: the fallback resend can't duplicate
