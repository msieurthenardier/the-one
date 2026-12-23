"""Sortie 30 leg 1: ``Message.stop_reason``, its codec pair, normalization, the cut-off WARNING,
the unfinished-block drop rule and the providers that carry them."""

from __future__ import annotations

import json
import logging
from types import SimpleNamespace
from typing import Any

import httpx2
import openai
import pytest

from the_one.db.codec import decode_messages, encode_messages, message_from_dict, message_to_dict
from the_one.llm import _stop_reason
from the_one.llm._stop_reason import (
    cut_off_reason,
    drop_unfinished_blocks,
    message_from_sdk,
    normalize_anthropic,
    normalize_openai,
)
from the_one.llm.anthropic_provider import AnthropicProvider
from the_one.llm.base import Message, ToolCall
from the_one.llm.mock import MockProvider
from the_one.llm.openai_provider import OpenAIProvider
from the_one.llm.openrouter_provider import OpenRouterProvider

# ---------------------------------------------------------------- AC1: the field and codec


def test_codec_round_trips_stop_reason():
    for reason in ("max_tokens", "context_window"):
        msgs = [Message.assistant("partial", stop_reason=reason)]
        back = decode_messages(encode_messages(msgs))
        assert back[0].stop_reason == reason


def test_codec_emits_stop_reason_only_when_set():
    assert "stop_reason" not in message_to_dict(Message.assistant("done"))
    assert message_to_dict(Message.assistant("x", stop_reason="max_tokens"))["stop_reason"] == (
        "max_tokens"
    )


def test_legacy_row_decodes_without_stop_reason_and_re_encodes_identically():
    legacy = message_to_dict(Message.assistant("hello", created_at="2026-01-01T00:00:00Z"))
    assert "stop_reason" not in legacy
    msg = message_from_dict(legacy)
    assert msg.stop_reason is None
    assert message_to_dict(msg) == legacy


def test_non_string_stop_reason_in_a_row_is_ignored():
    row = message_to_dict(Message.assistant("x"))
    row["stop_reason"] = 5
    assert message_from_dict(row).stop_reason is None


# ---------------------------------------------------------------- AC2: normalization


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("max_tokens", "max_tokens"),
        ("model_context_window_exceeded", "context_window"),
        ("end_turn", None),
        ("tool_use", None),
        (None, None),
    ],
)
def test_normalize_anthropic(raw, expected):
    assert normalize_anthropic(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("length", "max_tokens"), ("stop", None), ("tool_calls", None), (None, None)],
)
def test_normalize_openai(raw, expected):
    assert normalize_openai(raw) == expected


def test_cut_off_reason_only_for_an_assistant_reply_without_tool_calls():
    call = ToolCall(id="1", name="f", arguments={})
    assert cut_off_reason(Message.assistant("x", stop_reason="max_tokens")) == "max_tokens"
    assert cut_off_reason(Message.assistant("x", [call], stop_reason="max_tokens")) is None
    assert cut_off_reason(Message.assistant("x")) is None
    assert cut_off_reason(Message.user("x")) is None


# ---------------------------------------------------------------- AC4: the drop rule (pure)


@pytest.mark.parametrize(
    ("blocks", "expected"),
    [
        (["text", "tool_use-partial"], ["text"]),
        (["thinking", "A", "thinking-partial"], ["thinking", "A"]),
        (["thinking", "A", "B-partial"], ["thinking", "A"]),
        (["A", "text"], ["A"]),
        (["thinking"], ["thinking"]),
        (["thinking", "text-partial"], ["thinking", "text-partial"]),
    ],
)
def test_drop_unfinished_blocks(blocks, expected):
    kinds = {"A": "tool_use", "B-partial": "tool_use", "tool_use-partial": "tool_use"}
    out = drop_unfinished_blocks(blocks, kind=lambda b: kinds.get(b, "other"))
    assert out == expected


# ---------------------------------------------------------------- AC3/AC4: message_from_sdk


def _block(type_: str, **kw: Any) -> SimpleNamespace:
    return SimpleNamespace(type=type_, **kw)


def _usage(out: int = 7) -> SimpleNamespace:
    return SimpleNamespace(input_tokens=3, output_tokens=out)


def _final(content: list[Any], stop_reason: Any = "max_tokens", out: int = 7) -> SimpleNamespace:
    return SimpleNamespace(content=content, stop_reason=stop_reason, usage=_usage(out))


def _tool_use(id_: str, **inp: Any) -> SimpleNamespace:
    return _block("tool_use", id=id_, name="f", input=inp)


def test_message_from_sdk_drops_a_trailing_tool_call_on_a_cut_off():
    final = _final([_block("text", text="so far"), _tool_use("t1", paths=["a"])])
    msg = message_from_sdk(final, provider_name="anthropic", model="m")
    assert msg.content == "so far"
    assert msg.tool_calls == []
    assert msg.stop_reason == "max_tokens"


def test_message_from_sdk_drops_a_partial_thinking_block_after_the_last_tool_call():
    final = _final(
        [
            _block("thinking", thinking="t1", signature="s1"),
            _tool_use("A"),
            _block("thinking", thinking="t2", signature=None),
        ]
    )
    msg = message_from_sdk(final, provider_name="anthropic", model="m")
    assert [c.id for c in msg.tool_calls] == ["A"]
    assert [b.thinking for b in msg.thinking] == ["t1"]


def test_message_from_sdk_keeps_everything_when_no_tool_call_remains():
    final = _final([_block("thinking", thinking="t", signature="s")])
    msg = message_from_sdk(final, provider_name="anthropic", model="m")
    assert len(msg.thinking) == 1
    assert msg.content == ""
    assert msg.stop_reason == "max_tokens"


def test_message_from_sdk_keeps_blocks_when_not_a_cut_off():
    final = _final([_block("text", text="hi"), _tool_use("t1")], stop_reason="tool_use")
    msg = message_from_sdk(final, provider_name="anthropic", model="m")
    assert [c.id for c in msg.tool_calls] == ["t1"]
    assert msg.stop_reason is None


def test_message_from_sdk_without_a_stop_reason_attribute_is_not_a_cut_off():
    final = SimpleNamespace(content=[_block("text", text="ok")], usage=_usage())
    msg = message_from_sdk(final, provider_name="anthropic", model="m")
    assert msg.stop_reason is None
    assert msg.content == "ok"
    assert msg.usage.output_tokens == 7


def test_message_from_sdk_maps_context_window_and_redacted_thinking():
    final = _final(
        [_block("redacted_thinking", data="opaque"), _block("text", text="x")],
        stop_reason="model_context_window_exceeded",
    )
    msg = message_from_sdk(final, provider_name="anthropic", model="m")
    assert msg.stop_reason == "context_window"
    assert msg.thinking[0].data == "opaque"


# ---------------------------------------------------------------- AC2: the WARNING


def _cut_off_warnings(caplog) -> list[logging.LogRecord]:
    return [
        r
        for r in caplog.records
        if r.name == _stop_reason.logger.name and r.levelno == logging.WARNING
    ]


def test_one_warning_per_cut_off_naming_provider_model_reason_and_tokens(caplog):
    caplog.set_level(logging.WARNING)
    message_from_sdk(
        _final([_block("text", text="x")], out=16384), provider_name="anthropic", model="claude-x"
    )
    (rec,) = _cut_off_warnings(caplog)
    text = rec.getMessage()
    assert "anthropic" in text
    assert "claude-x" in text
    assert "max_tokens" in text
    assert "16384" in text


def test_no_warning_for_a_normal_reply(caplog):
    caplog.set_level(logging.WARNING)
    message_from_sdk(
        _final([_block("text", text="x")], stop_reason="end_turn"),
        provider_name="anthropic",
        model="m",
    )
    assert _cut_off_warnings(caplog) == []


# ---------------------------------------------------------------- Anthropic providers


class _Create:
    def __init__(self, response: Any) -> None:
        self.response = response

    async def __call__(self, **kwargs: Any) -> Any:
        return self.response


class _AsyncTexts:
    def __init__(self, texts: list[str]) -> None:
        self._texts = texts

    def __aiter__(self):
        return self

    async def __anext__(self) -> str:
        if not self._texts:
            raise StopAsyncIteration
        return self._texts.pop(0)


class _StreamCM:
    def __init__(self, final: Any) -> None:
        self._final = final

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc: Any) -> bool:
        return False

    @property
    def text_stream(self):
        return _AsyncTexts(["so far"])

    async def get_final_message(self) -> Any:
        return self._final


def _anthropic(monkeypatch) -> AnthropicProvider:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    return AnthropicProvider(model="claude-test")


async def test_anthropic_complete_carries_the_stop_reason_and_drops_the_call(monkeypatch, caplog):
    caplog.set_level(logging.WARNING)
    prov = _anthropic(monkeypatch)
    final = _final([_block("text", text="so far"), _tool_use("t1", x=1)])
    monkeypatch.setattr(prov.client.messages, "create", _Create(final))
    msg = await prov.complete([Message.user("go")])
    assert msg.stop_reason == "max_tokens"
    assert msg.tool_calls == []
    assert len(_cut_off_warnings(caplog)) == 1


async def test_anthropic_stream_final_chunk_takes_calls_from_the_built_message(monkeypatch, caplog):
    caplog.set_level(logging.WARNING)
    prov = _anthropic(monkeypatch)
    final = _final([_block("text", text="so far"), _tool_use("t1", x=1)])
    monkeypatch.setattr(prov.client.messages, "stream", lambda **kw: _StreamCM(final))
    chunks = [c async for c in prov.stream([Message.user("go")])]
    last = chunks[-1]
    assert last.is_final
    assert last.message.stop_reason == "max_tokens"
    assert last.tool_calls == []  # the dropped call cannot ride the chunk
    assert last.usage is last.message.usage
    assert len(_cut_off_warnings(caplog)) == 1


async def test_anthropic_normal_reply_has_no_stop_reason(monkeypatch, caplog):
    caplog.set_level(logging.WARNING)
    prov = _anthropic(monkeypatch)
    final = _final([_block("text", text="done")], stop_reason="end_turn")
    monkeypatch.setattr(prov.client.messages, "create", _Create(final))
    msg = await prov.complete([Message.user("go")])
    assert msg.stop_reason is None
    assert _cut_off_warnings(caplog) == []


# ---------------------------------------------------------------- OpenAI format


def _openai_provider(cls, handler, **kw: Any):
    prov = cls(model="gpt-test", api_key="x", **kw)
    prov.client = openai.AsyncOpenAI(
        api_key="x",
        base_url="http://test/v1",
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
    )
    return prov


_GOOD_CALL = {"id": "a", "type": "function", "function": {"name": "f", "arguments": '{"x": 1}'}}
_BAD_ARGS = '{"paths": ["a", '
_PARTIAL_CALL = {"id": "b", "type": "function", "function": {"name": "g", "arguments": _BAD_ARGS}}


def _completion(finish: str, calls: list[dict], content: str | None = None) -> dict:
    return {
        "id": "c1",
        "object": "chat.completion",
        "created": 0,
        "model": "gpt-test",
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content, "tool_calls": calls or None},
                "finish_reason": finish,
            }
        ],
        "usage": {"prompt_tokens": 5, "completion_tokens": 9, "total_tokens": 14},
    }


@pytest.mark.parametrize("cls", [OpenAIProvider, OpenRouterProvider])
async def test_openai_complete_cut_off_drops_the_last_call_before_parsing(monkeypatch, caplog, cls):
    caplog.set_level(logging.WARNING)
    body = _completion("length", [_GOOD_CALL, _PARTIAL_CALL])
    prov = _openai_provider(cls, lambda req: httpx2.Response(200, json=body))

    real_loads = json.loads

    def loads(s, *a, **kw):
        if s == _BAD_ARGS:
            raise AssertionError("the dropped call's arguments must never be parsed")
        return real_loads(s, *a, **kw)

    monkeypatch.setattr(json, "loads", loads)
    msg = await prov.complete([Message.user("go")], max_tokens=100)
    assert [c.id for c in msg.tool_calls] == ["a"]
    assert msg.stop_reason == "max_tokens"
    (rec,) = _cut_off_warnings(caplog)
    assert prov.name in rec.getMessage()
    assert "9" in rec.getMessage()


async def test_openai_complete_normal_finish_keeps_every_call_and_no_reason(caplog):
    caplog.set_level(logging.WARNING)
    body = _completion("tool_calls", [_GOOD_CALL])
    prov = _openai_provider(OpenAIProvider, lambda req: httpx2.Response(200, json=body))
    msg = await prov.complete([Message.user("go")], max_tokens=100)
    assert [c.id for c in msg.tool_calls] == ["a"]
    assert msg.stop_reason is None
    assert _cut_off_warnings(caplog) == []


def _sse(*events: dict) -> str:
    return "".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n\n"


def _delta(index: int, id_: str, name: str, args: str, finish: str | None = None) -> dict:
    call = {"index": index, "function": {"name": name, "arguments": args}}
    if id_:
        call["id"] = id_
    return {"choices": [{"index": 0, "delta": {"tool_calls": [call]}, "finish_reason": finish}]}


@pytest.mark.parametrize("cls", [OpenAIProvider, OpenRouterProvider])
async def test_openai_stream_cut_off_drops_the_highest_index(caplog, cls):
    caplog.set_level(logging.WARNING)
    sse = _sse(
        {"choices": [{"index": 0, "delta": {"content": "so far"}, "finish_reason": None}]},
        _delta(0, "a", "f", '{"x": 1}'),
        _delta(1, "b", "g", _BAD_ARGS, finish="length"),
        {"choices": [], "usage": {"prompt_tokens": 5, "completion_tokens": 9}},
    )
    prov = _openai_provider(
        cls,
        lambda req: httpx2.Response(200, text=sse, headers={"content-type": "text/event-stream"}),
    )
    chunks = [c async for c in prov.stream([Message.user("go")], max_tokens=100)]
    final = chunks[-1]
    assert [c.id for c in final.tool_calls] == ["a"]
    assert final.message.stop_reason == "max_tokens"
    assert len(_cut_off_warnings(caplog)) == 1


async def test_openai_stream_takes_the_last_non_none_finish_reason():
    sse = _sse(
        {"choices": [{"index": 0, "delta": {"content": "a"}, "finish_reason": None}]},
        {"choices": [{"index": 0, "delta": {"content": "b"}, "finish_reason": "length"}]},
        {"choices": [], "usage": {"prompt_tokens": 1, "completion_tokens": 2}},
    )
    prov = _openai_provider(
        OpenAIProvider,
        lambda req: httpx2.Response(200, text=sse, headers={"content-type": "text/event-stream"}),
    )
    chunks = [c async for c in prov.stream([Message.user("go")], max_tokens=100)]
    assert chunks[-1].message.stop_reason == "max_tokens"
    assert chunks[-1].message.content == "ab"


# ---------------------------------------------------------------- AC5: the mock


def _mock(**response: Any) -> MockProvider:
    return MockProvider(config={"response": {"content": "one two three", **response}})


async def test_mock_complete_scripts_stop_reason_and_output_tokens(caplog):
    caplog.set_level(logging.WARNING)
    msg = await _mock(stop_reason="max_tokens", output_tokens=16384).complete([Message.user("go")])
    assert msg.stop_reason == "max_tokens"
    assert msg.usage.output_tokens == 16384
    assert len(_cut_off_warnings(caplog)) == 1


async def test_mock_default_stream_path_logs_once(caplog):
    caplog.set_level(logging.WARNING)
    chunks = [c async for c in _mock(stop_reason="context_window").stream([Message.user("go")])]
    assert chunks[-1].message.stop_reason == "context_window"
    assert len(_cut_off_warnings(caplog)) == 1


async def test_mock_stream_chunks_path_carries_both(caplog):
    caplog.set_level(logging.WARNING)
    prov = MockProvider(
        config={
            "stream_chunks": ["a ", "b"],
            "response": {"stop_reason": "max_tokens", "output_tokens": 500},
        }
    )
    chunks = [c async for c in prov.stream([Message.user("go")])]
    assert chunks[-1].message.stop_reason == "max_tokens"
    assert chunks[-1].usage.output_tokens == 500
    assert len(_cut_off_warnings(caplog)) == 1


async def test_mock_without_a_stop_reason_is_unchanged(caplog):
    caplog.set_level(logging.WARNING)
    msg = await _mock().complete([Message.user("go")])
    assert msg.stop_reason is None
    assert msg.usage.output_tokens == 3
    assert _cut_off_warnings(caplog) == []
