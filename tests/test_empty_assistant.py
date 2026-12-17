"""Sortie 30 DD4 (squawk 0367): a stored reply with no text and no tool calls is never sent to
Anthropic, on the first attempt, the retry and the image path."""

from __future__ import annotations

import pytest
from _image_helpers import call, img, result, thinking

from the_one.llm import _image_wire as wire
from the_one.llm.anthropic_provider import AnthropicProvider, _strip_thinking_blocks
from the_one.llm.base import Message, ThinkingBlock, ToolCall, ToolResult

# ---------------------------------------------------------------- the predicate


@pytest.mark.parametrize(
    "content",
    [
        "",
        [],
        [{"type": "thinking", "thinking": "t", "signature": "s"}],
        [{"type": "redacted_thinking", "data": "d"}],
        [{"type": "thinking", "thinking": "t"}, {"type": "redacted_thinking", "data": "d"}],
    ],
)
def test_empty_assistant_shapes(content):
    assert wire.is_empty_assistant_api({"role": "assistant", "content": content})


@pytest.mark.parametrize(
    "api",
    [
        {"role": "assistant", "content": "hi"},
        {"role": "assistant", "content": [{"type": "text", "text": "hi"}]},
        {"role": "assistant", "content": [{"type": "thinking", "thinking": "t"}, {"type": "text"}]},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "1", "name": "f"}]},
        {"role": "user", "content": ""},
        {"role": "user", "content": []},
    ],
)
def test_non_empty_or_non_assistant_is_kept(api):
    assert not wire.is_empty_assistant_api(api)


def test_message_level_twin():
    tb = [ThinkingBlock(type="thinking", thinking="t", signature="s")]
    assert wire.builds_empty_assistant(Message.assistant("", thinking=tb))
    assert wire.builds_empty_assistant(Message.assistant(""))
    assert not wire.builds_empty_assistant(Message.assistant("x"))
    assert not wire.builds_empty_assistant(
        Message.assistant("", [ToolCall(id="1", name="f", arguments={})])
    )
    assert not wire.builds_empty_assistant(Message.user(""))


# ---------------------------------------------------------------- _build_kwargs


def _provider(monkeypatch, *, thinking_on: bool) -> AnthropicProvider:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    return AnthropicProvider(model="claude-test", config={"thinking_enabled": thinking_on})


def _roles(kwargs) -> list[str]:
    return [m["role"] for m in kwargs["messages"]]


def test_thinking_off_a_stored_thinking_only_reply_is_not_sent_empty(monkeypatch):
    prov = _provider(monkeypatch, thinking_on=False)
    history = [
        Message.user("go"),
        Message.assistant("", thinking=thinking(), stop_reason="max_tokens"),
        Message.user("continue"),
    ]
    kwargs = prov._build_kwargs(history, None, 0.0, 100)
    assert {"role": "assistant", "content": ""} not in kwargs["messages"]
    assert _roles(kwargs) == ["user", "user"]


def test_thinking_on_a_thinking_only_reply_is_not_sent(monkeypatch):
    prov = _provider(monkeypatch, thinking_on=True)
    history = [
        Message.user("go"),
        Message.assistant("", thinking=thinking(), stop_reason="max_tokens"),
        Message.user("continue"),
    ]
    kwargs = prov._build_kwargs(history, None, 0.0, 100)
    assert "thinking" in kwargs  # the request itself still thinks
    assert "assistant" not in _roles(kwargs)


def test_a_normal_history_builds_the_byte_identical_request(monkeypatch):
    prov = _provider(monkeypatch, thinking_on=False)
    history = [
        Message.system("sys"),
        Message.user("hi"),
        Message.assistant("yo", [ToolCall(id="t1", name="f", arguments={"a": 1})]),
        Message.tool(ToolResult("t1", "res")),
        Message.assistant("done"),
        Message.user("next"),
    ]
    kwargs = prov._build_kwargs(history, None, 0.0, 100)
    assert kwargs == {
        "model": "claude-test",
        "messages": [
            {"role": "user", "content": "hi"},
            {
                "role": "assistant",
                "content": [
                    {"type": "text", "text": "yo"},
                    {"type": "tool_use", "id": "t1", "name": "f", "input": {"a": 1}},
                ],
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": "t1",
                        "content": "res",
                        "is_error": False,
                    }
                ],
            },
            {"role": "assistant", "content": "done"},
            {"role": "user", "content": "next"},
        ],
        "max_tokens": 100,
        "temperature": 0.0,
        "system": [
            {"type": "text", "text": "sys", "cache_control": {"type": "ephemeral"}},
        ],
        "cache_control": {"type": "ephemeral"},
    }


def test_the_current_user_message_is_never_removed(monkeypatch):
    prov = _provider(monkeypatch, thinking_on=False)
    history = [Message.assistant("", thinking=thinking()), Message.user("go")]
    kwargs = prov._build_kwargs(history, None, 0.0, 100)
    assert kwargs["messages"] == [{"role": "user", "content": "go"}]


# ---------------------------------------------------------------- the retry strip


def test_retry_strip_drops_a_message_the_strip_empties_and_one_already_empty():
    kwargs = {
        "messages": [
            {"role": "user", "content": "go"},
            {"role": "assistant", "content": [{"type": "thinking", "thinking": "t"}]},
            {"role": "assistant", "content": ""},
            {
                "role": "assistant",
                "content": [{"type": "thinking", "thinking": "t"}, {"type": "text", "text": "x"}],
            },
        ]
    }
    _strip_thinking_blocks(kwargs)
    assert kwargs["messages"] == [
        {"role": "user", "content": "go"},
        {"role": "assistant", "content": [{"type": "text", "text": "x"}]},
    ]


# ---------------------------------------------------------------- the image path


def test_drop_earlier_thinking_uses_the_same_rule():
    history = [
        Message.user("one"),
        call("a"),
        result("a", img(1)),
        Message.assistant("", thinking=thinking()),
        Message.user("two"),
    ]
    api = [
        {"role": "user", "content": "one"},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "a", "name": "shot"}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "a"}]},
        {"role": "assistant", "content": [{"type": "thinking", "thinking": "reasoning"}]},
        {"role": "user", "content": "two"},
    ]
    out = wire.drop_earlier_thinking(history, api)
    assert [m["role"] for m in out] == ["user", "assistant", "user", "user"]


def test_unclosed_after_images_skips_a_left_out_cut_off_reply():
    history = [
        Message.user("one"),
        call("a"),
        result("a", img(1)),
        Message.assistant("", thinking=thinking(), stop_reason="max_tokens"),
        Message.user("continue"),
    ]
    assert wire.unclosed_after_images(history)
    # A reply with text closes the loop, as before.
    closed = [*history[:3], Message.assistant("done"), Message.user("continue")]
    assert not wire.unclosed_after_images(closed)


def test_a_cut_off_reply_after_a_tool_image_keeps_thinking_off_for_the_request(monkeypatch):
    prov = _provider(monkeypatch, thinking_on=True)
    history = [
        Message.user("one"),
        call("a"),
        result("a", img(1)),
        Message.assistant("", thinking=thinking(), stop_reason="max_tokens"),
        Message.user("continue"),
    ]
    kwargs = prov._build_kwargs(history, None, 0.0, 100)
    # Sortie 29 DD6: the unclosed turn goes without thinking at all, and the empty reply is out.
    assert "thinking" not in kwargs
    assert [m["role"] for m in kwargs["messages"]][-2:] == ["user", "user"]
