"""``the-one doctor``: one ``complete`` and one ``stream`` through each LLM SDK (sortie 33 DD10).

The SDKs import many modules only at first use, so a frozen build can import our provider
modules and still fail the first chat. Each provider is built as a chat builds it (default
transport, so the TLS trust store loads too), then its client is swapped for one on an
in-memory ``httpx2.MockTransport``: no network, and only a dummy key.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

_KEY = "doctor-probe-not-a-key"


def _sse(events: list[tuple[str | None, str]]) -> str:
    return "".join(f"event: {e}\ndata: {d}\n\n" if e else f"data: {d}\n\n" for e, d in events)


def _anthropic_reply(stream: bool) -> dict[str, Any]:
    message = {
        "id": "msg_probe",
        "type": "message",
        "role": "assistant",
        "model": "probe",
        "content": [{"type": "text", "text": "ok"}],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }
    if not stream:
        return {"json": message}
    start = {**message, "content": [], "stop_reason": None}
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
    return {"text": _sse([(e["type"], json.dumps(e)) for e in events])}


def _anthropic_thinking_reply(stream: bool) -> dict[str, Any]:
    """A signed thinking block then text, so the beta thinking types load too (sortie 38)."""
    thinking = {"type": "thinking", "thinking": "hm", "signature": "probe"}
    message = {
        "id": "msg_probe",
        "type": "message",
        "role": "assistant",
        "model": "probe",
        "content": [thinking, {"type": "text", "text": "ok"}],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }
    if not stream:
        return {"json": message}
    start = {**message, "content": [], "stop_reason": None}
    empty = {"type": "thinking", "thinking": "", "signature": ""}
    events = [
        {"type": "message_start", "message": start},
        {"type": "content_block_start", "index": 0, "content_block": empty},
        {
            "type": "content_block_delta",
            "index": 0,
            "delta": {"type": "thinking_delta", "thinking": "hm"},
        },
        {
            "type": "content_block_delta",
            "index": 0,
            "delta": {"type": "signature_delta", "signature": "probe"},
        },
        {"type": "content_block_stop", "index": 0},
        {"type": "content_block_start", "index": 1, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": "ok"}},
        {"type": "content_block_stop", "index": 1},
        {
            "type": "message_delta",
            "delta": {"stop_reason": "end_turn", "stop_sequence": None},
            "usage": {"output_tokens": 1},
        },
        {"type": "message_stop"},
    ]
    return {"text": _sse([(e["type"], json.dumps(e)) for e in events])}


def _openai_reply(stream: bool) -> dict[str, Any]:
    base = {"id": "chatcmpl-probe", "created": 0, "model": "probe"}
    text = {"role": "assistant", "content": "ok"}
    if not stream:
        choice = {"index": 0, "message": text, "finish_reason": "stop"}
        return {"json": {**base, "object": "chat.completion", "choices": [choice]}}
    chunk = {
        **base,
        "object": "chat.completion.chunk",
        "choices": [{"index": 0, "delta": text, "finish_reason": "stop"}],
    }
    return {"text": _sse([(None, json.dumps(chunk)), (None, "[DONE]")])}


async def _exercise(provider: Any, factory: Any, reply: Any, *, thinks: bool = False) -> None:
    import httpx2

    from the_one.llm._sdk_clients import build_client
    from the_one.llm.base import Message

    def handler(request: Any) -> Any:
        stream = bool(json.loads(request.content).get("stream"))
        headers = {"content-type": "text/event-stream" if stream else "application/json"}
        return httpx2.Response(200, headers=headers, **reply(stream))

    await provider.aclose()
    provider.client = build_client(
        factory,
        api_key=_KEY,
        max_retries=0,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
    )
    try:
        messages = [Message.user("probe")]
        answer = await provider.complete(messages, max_tokens=16)
        chunks = [c async for c in provider.stream(messages, max_tokens=16)]
        if answer.content != "ok" or "".join(c.content for c in chunks) != "ok":
            raise RuntimeError(f"{provider.name}: unexpected reply from the fake transport")
        final = next((c.message for c in chunks if c.is_final), None)
        if thinks and not all(m is not None and m.thinking for m in (answer, final)):
            raise RuntimeError(f"{provider.name}: the fake transport's thinking was lost")
    finally:
        await provider.aclose()


async def _exercise_all() -> None:
    import anthropic
    import openai

    from the_one.llm.anthropic_provider import AnthropicProvider
    from the_one.llm.openai_provider import OpenAIProvider

    await _exercise(
        AnthropicProvider(model="claude-haiku-4-5", api_key=_KEY),
        anthropic.AsyncAnthropic,
        _anthropic_reply,
    )
    # Sortie 38: thinking on a model that runs the prefix check goes through ``client.beta``.
    await _exercise(
        AnthropicProvider(
            model="claude-sonnet-5-5", api_key=_KEY, config={"thinking_enabled": True}
        ),
        anthropic.AsyncAnthropic,
        _anthropic_thinking_reply,
        thinks=True,
    )
    await _exercise(OpenAIProvider(model="gpt-4o", api_key=_KEY), openai.AsyncOpenAI, _openai_reply)


def exercise_sdks() -> None:
    """Run the check; raise on any failure."""
    asyncio.run(_exercise_all())
