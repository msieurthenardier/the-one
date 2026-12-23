"""Answer the Claude and OpenAI SDKs from memory, at the transport (sortie 33).

:func:`capture_sdk_requests` patches ``httpx2.AsyncClient.__init__``, so a client our own code
builds (with its headers, credential and timeout) sends into a ``MockTransport`` and the test
reads the request actually sent.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import httpx2

ANTHROPIC_MESSAGE: dict[str, Any] = {
    "id": "msg_1",
    "type": "message",
    "role": "assistant",
    "model": "m",
    "content": [{"type": "text", "text": "ok"}],
    "stop_reason": "end_turn",
    "stop_sequence": None,
    "usage": {"input_tokens": 1, "output_tokens": 1},
}


def _sse(events: list[tuple[str | None, str]]) -> str:
    return "".join(f"event: {e}\ndata: {d}\n\n" if e else f"data: {d}\n\n" for e, d in events)


def _is_stream(request: httpx2.Request) -> bool:
    return bool(request.content and json.loads(request.content).get("stream"))


def anthropic_ok(request: httpx2.Request) -> httpx2.Response:
    """A successful reply to a Claude request, streamed or not (or an empty model list)."""
    if request.url.path.endswith("/models"):
        return httpx2.Response(200, json={"data": [], "has_more": False})
    if not _is_stream(request):
        return httpx2.Response(200, json=ANTHROPIC_MESSAGE)
    start = {**ANTHROPIC_MESSAGE, "content": [], "stop_reason": None}
    events = [
        {"type": "message_start", "message": start},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "ok"}},
        {"type": "content_block_stop", "index": 0},
        {
            "type": "message_delta",
            "delta": {"stop_reason": "end_turn", "stop_sequence": None},
            "usage": {"output_tokens": 1},
        },
        {"type": "message_stop"},
    ]
    return httpx2.Response(
        200,
        text=_sse([(e["type"], json.dumps(e)) for e in events]),
        headers={"content-type": "text/event-stream"},
    )


def openai_ok(request: httpx2.Request) -> httpx2.Response:
    """A successful chat completion, streamed or not (or an empty model list)."""
    if request.url.path.endswith("/models"):
        return httpx2.Response(200, json={"object": "list", "data": []})
    base = {"id": "c1", "created": 0, "model": "m"}
    reply = {"role": "assistant", "content": "ok"}
    if not _is_stream(request):
        choice = {"index": 0, "message": reply, "finish_reason": "stop"}
        return httpx2.Response(200, json={**base, "object": "chat.completion", "choices": [choice]})
    chunk = {
        **base,
        "object": "chat.completion.chunk",
        "choices": [{"index": 0, "delta": reply, "finish_reason": "stop"}],
    }
    return httpx2.Response(
        200,
        text=_sse([(None, json.dumps(chunk)), (None, "[DONE]")]),
        headers={"content-type": "text/event-stream"},
    )


def capture_sdk_requests(
    monkeypatch: Any, handler: Callable[[httpx2.Request], httpx2.Response]
) -> list[httpx2.Request]:
    """Route every ``httpx2.AsyncClient`` built from now on into ``handler``; return the
    list the requests are recorded in."""
    sent: list[httpx2.Request] = []
    original_init = httpx2.AsyncClient.__init__

    def record(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return handler(request)

    def patched_init(self: Any, *args: Any, **kwargs: Any) -> None:
        kwargs["transport"] = httpx2.MockTransport(record)
        original_init(self, *args, **kwargs)

    monkeypatch.setattr(httpx2.AsyncClient, "__init__", patched_init)
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.lower(), raising=False)
    return sent
