"""Sortie 38 leg 2: providers and models that take no changes mid-chat send what they sent.

The expected bodies are literals captured from the converters before leg 2 edited them.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import httpx2
import pytest

from the_one.agent.chat_prefix import adopt_history
from the_one.agent.core import Agent
from the_one.db.codec import decode_messages, encode_messages
from the_one.llm.base import Message, ThinkingBlock, ToolCall, ToolResult
from the_one.llm.registry import get_provider
from the_one.tools.base import ToolRegistry

TOOL = {
    "name": "lookup",
    "description": "Look a thing up.",
    "parameters": {"type": "object", "properties": {"q": {"type": "string"}}, "required": ["q"]},
}


def history() -> list[Message]:
    first = Message.user("find it")
    first.page = {"line": "Home"}
    first.peer_name = "Alice"
    reply = Message.assistant(
        "Looking.", tool_calls=[ToolCall(id="toolu_1", name="lookup", arguments={"q": "it"})]
    )
    reply.thinking = [ThinkingBlock(type="thinking", thinking="hm", signature="sig1")]
    return [
        Message.system("sys"),
        first,
        reply,
        Message.tool(ToolResult(tool_call_id="toolu_1", content="found")),
        Message.assistant("Done."),
        Message.user("again"),
    ]


USER = "[Page: Home]\n[from Alice]: find it"
FUNCTION = {"type": "function", "function": TOOL}
_CALL = {"id": "toolu_1", "type": "function"}
OPENAI_MESSAGES = [
    {"role": "system", "content": "sys"},
    {"role": "user", "content": USER},
    {
        "role": "assistant",
        "content": "Looking.",
        "tool_calls": [{**_CALL, "function": {"name": "lookup", "arguments": '{"q": "it"}'}}],
    },
    {"role": "tool", "tool_call_id": "toolu_1", "content": "found"},
    {"role": "assistant", "content": "Done."},
    {"role": "user", "content": "again"},
]
OLLAMA_MESSAGES = [
    {"role": "system", "content": "sys"},
    {"role": "user", "content": USER},
    {
        "role": "assistant",
        "content": "Looking.",
        "tool_calls": [{"function": {"name": "lookup", "arguments": {"q": "it"}}}],
    },
    {"role": "tool", "content": "found"},
    {"role": "assistant", "content": "Done."},
    {"role": "user", "content": "again"},
]
_CACHE = {"type": "ephemeral"}
_USE = {"type": "tool_use", "id": "toolu_1", "name": "lookup", "input": {"q": "it"}}
_TEXT = {"type": "text", "text": "Looking."}
_THINK = {"type": "thinking", "thinking": "hm", "signature": "sig1"}


def _claude(model: str, reply: list[dict], **extra: Any) -> dict:
    return {
        "model": model,
        "max_tokens": 100,
        "cache_control": _CACHE,
        "system": [{"type": "text", "text": "sys", "cache_control": _CACHE}],
        "tools": [
            {
                "name": "lookup",
                "description": "Look a thing up.",
                "input_schema": TOOL["parameters"],
            }
        ],
        "messages": [
            {"role": "user", "content": USER},
            {"role": "assistant", "content": reply},
            {
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": "toolu_1",
                        "content": "found",
                        "is_error": False,
                    }
                ],
            },
            {"role": "assistant", "content": "Done."},
            {"role": "user", "content": "again"},
        ],
        **extra,
    }


def _open(model: str) -> dict:
    return {
        "model": model,
        "messages": OPENAI_MESSAGES,
        "max_tokens": 100,
        "temperature": 0.0,
        "tools": [FUNCTION],
    }


CASES = {
    "openai": ("openai", {"model": "gpt-4o-mini", "api_key": "k"}, _open("gpt-4o-mini")),
    "openrouter": (
        "openrouter",
        {"model": "anthropic/claude-sonnet-5.6", "api_key": "k"},
        _open("anthropic/claude-sonnet-5.6"),
    ),
    "ollama": (
        "ollama",
        {"model": "llama3", "base_url": "http://127.0.0.1:1/v1", "native_api": True},
        {
            "model": "llama3",
            "messages": OLLAMA_MESSAGES,
            "options": {"temperature": 0.0, "num_predict": 100},
            "tools": [FUNCTION],
            "stream": False,
        },
    ),
    "sonnet-5": (
        "anthropic",
        {"model": "claude-sonnet-5", "api_key": "k", "config": {"thinking_enabled": True}},
        _claude(
            "claude-sonnet-5",
            [_THINK, _TEXT, _USE],
            thinking={"type": "adaptive", "display": "summarized"},
        ),
    ),
    "haiku-4-5": (
        "anthropic",
        {"model": "claude-haiku-4-5", "api_key": "k", "config": {"thinking_enabled": True}},
        _claude("claude-haiku-4-5", [_TEXT, _USE]),
    ),
}


def _answer(library: Any, request: Any, sent: list[dict]) -> Any:
    path = request.url.path
    if request.method == "GET":
        return library.Response(200, json={"data": [], "object": "list", "has_more": False})
    if path.endswith("/api/show"):
        return library.Response(200, json={"capabilities": ["tools"], "model_info": {}})
    sent.append(json.loads(request.content))
    if path.endswith("/api/chat"):
        reply = {"role": "assistant", "content": "ok"}
        return library.Response(200, json={"message": reply, "done": True, "done_reason": "stop"})
    if path.endswith("/messages"):
        return library.Response(
            200,
            json={
                "id": "m",
                "type": "message",
                "role": "assistant",
                "model": "m",
                "content": [{"type": "text", "text": "ok"}],
                "stop_reason": "end_turn",
                "stop_sequence": None,
                "usage": {"input_tokens": 1, "output_tokens": 1},
            },
        )
    message = {"role": "assistant", "content": "ok"}
    return library.Response(
        200,
        json={
            "id": "c",
            "created": 0,
            "model": "m",
            "object": "chat.completion",
            "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
        },
    )


@pytest.fixture
def sent(monkeypatch) -> list[dict]:
    bodies: list[dict] = []
    for library in (httpx, httpx2):
        original = library.AsyncClient.__init__

        def patched(self, *args, _original=original, _library=library, **kwargs):
            kwargs["transport"] = _library.MockTransport(lambda r: _answer(_library, r, bodies))
            _original(self, *args, **kwargs)

        monkeypatch.setattr(library.AsyncClient, "__init__", patched)
    monkeypatch.delenv("THE_ONE_ANTHROPIC_EXTENDED_THINKING", raising=False)
    return bodies


def moved() -> list[Message]:
    """The same history as a chat on a model that takes changes stored it."""
    stored = history()
    stored[0] = Message.system("the record's prompt")
    stored[0].prefix = {"tools": [TOOL], "sources": {"rules": "x"}, "rejected": []}
    stored[0].prefix.update(notes="notes", date="Today is Sunday.")
    stored[1].context_update = "[Update: Today is Monday.]"
    stored[1].tool_changes = [{"add": {**TOOL, "name": "found"}}]
    stored[3].tool_changes = [{"remove": "lookup"}]
    return decode_messages(encode_messages(stored))


@pytest.mark.parametrize("case", CASES)
async def test_a_chat_moved_from_a_supported_model_sends_the_same(sent, case):
    name, kwargs, expected = CASES[case]
    agent = Agent(llm=get_provider(name, **kwargs), tools=ToolRegistry(), system_prompt="sys")

    adopt_history(agent, moved())
    await agent.llm.complete(agent.messages, [TOOL], max_tokens=100)

    assert sent == [expected]
