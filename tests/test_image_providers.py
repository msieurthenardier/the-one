"""Sortie 29 leg 1: each provider's request carries tool images in its native shape, Claude's
thinking rule holds across a codec round trip, and a model that rejects images is retried once
(AC8 to AC12). Captured requests only: no network, no live model."""

from __future__ import annotations

import copy
import json
from types import SimpleNamespace
from typing import Any

import httpx
import httpx2
import openai
import pytest
from _image_helpers import B64, call, img, result, thinking, turn_with_images

from tests.fixtures.tool_schemas import make_bad_request
from tests.test_anthropic_provider import (
    _CreateRecorder,
    _StreamCM,
    _StreamRecorder,
    _StubContentBlock,
    _StubResponse,
)
from the_one.db.codec import decode_messages, encode_messages
from the_one.llm import _image_wire as wire
from the_one.llm import anthropic_provider as ap
from the_one.llm import ollama_api
from the_one.llm.anthropic_plan_provider import AnthropicPlanProvider, AnthropicPlanTokenProvider
from the_one.llm.anthropic_provider import AnthropicProvider
from the_one.llm.base import Message
from the_one.llm.ollama_provider import OllamaProvider
from the_one.llm.openai_provider import OpenAIProvider
from the_one.llm.openrouter_provider import OpenRouterProvider


class _Snap(_CreateRecorder):
    """Records a copy of each request: the provider strips its live kwargs in place."""

    async def __call__(self, **kwargs: Any) -> Any:
        return await super().__call__(**copy.deepcopy(kwargs))


class _SnapStream(_StreamRecorder):
    def __call__(self, **kwargs: Any) -> Any:
        return super().__call__(**copy.deepcopy(kwargs))


ON = {"thinking_enabled": True}
_REQ = httpx.Request("POST", "http://test/v1/chat/completions")


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.delenv("THE_ONE_ANTHROPIC_EXTENDED_THINKING", raising=False)
    wire._clear_no_image_models()
    ap._clear_no_thinking_models()

    async def _unknown(base_url: str, model: str):
        return None

    monkeypatch.setattr(ollama_api, "get_model_capabilities", _unknown)
    yield
    wire._clear_no_image_models()
    ap._clear_no_thinking_models()


# ====================================================================== Anthropic


def _claude(cls=AnthropicProvider, model="claude-sonnet-4-6", config=ON):
    if cls is AnthropicProvider:
        return AnthropicProvider(model=model, api_key="sk-test", config=config)
    return cls(model=model, access_token="tok", config=config)


CLAUDES = [AnthropicProvider, AnthropicPlanProvider, AnthropicPlanTokenProvider]


def _tool_result_content(kwargs: dict[str, Any], index: int = -1) -> Any:
    return kwargs["messages"][index]["content"][0]["content"]


@pytest.mark.parametrize("cls", CLAUDES)
def test_anthropic_sends_a_tool_result_with_text_then_image_blocks(cls) -> None:
    kw = _claude(cls)._build_kwargs(turn_with_images(img(1), img(2)), None, 100)
    assert _tool_result_content(kw) == [
        {"type": "text", "text": "shot done"},
        {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": B64}},
        {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": B64}},
    ]


@pytest.mark.parametrize("cls", CLAUDES)
def test_anthropic_without_window_images_is_byte_identical_to_before(cls) -> None:
    kw = _claude(cls)._build_kwargs(turn_with_images(), None, 100)
    assert kw["messages"][-1] == {
        "role": "user",
        "content": [
            {"type": "tool_result", "tool_use_id": "c1", "content": "shot done", "is_error": False}
        ],
    }
    # Metadata only (a restored chat): the same string content.
    kw = _claude(cls)._build_kwargs(turn_with_images(img(1, data=None)), None, 100)
    assert _tool_result_content(kw) == "shot done"


def test_anthropic_sends_only_stored_images_the_first_20() -> None:
    images = [img(0, stored=False)] + [img(i) for i in range(1, 26)]
    kw = _claude()._build_kwargs(turn_with_images(*images), None, 100)
    blocks = _tool_result_content(kw)
    assert len([b for b in blocks if b["type"] == "image"]) == 20


def _earlier_image_chat() -> list[Message]:
    """Turn one used a tool image (thinking before and after it); turn two is under way."""
    return [
        Message.system("sys"),
        Message.user("one"),
        Message.assistant("", tool_calls=call("a").tool_calls, thinking=thinking("t1")),
        result("a", img(1)),
        Message.assistant("I see it", thinking=thinking("t2")),
        Message.user("two"),
        Message.assistant("", tool_calls=call("b").tool_calls, thinking=thinking("t3")),
        result("b"),
    ]


def _thinking_texts(kwargs: dict[str, Any]) -> list[str]:
    return [
        b["thinking"]
        for m in kwargs["messages"]
        if m["role"] == "assistant" and isinstance(m["content"], list)
        for b in m["content"]
        if b["type"] == "thinking"
    ]


@pytest.mark.parametrize("cls", CLAUDES)
def test_dd6_no_thinking_before_the_last_user_message_when_an_earlier_turn_had_an_image(
    cls,
) -> None:
    kw = _claude(cls)._build_kwargs(_earlier_image_chat(), None, 100)
    assert _thinking_texts(kw) == ["t3"]  # t1 and t2 gone, the current turn's kept
    assert kw["thinking"] == {"type": "adaptive", "display": "summarized"}
    assert all(m["content"] not in ("", []) for m in kw["messages"])


def test_dd6_holds_across_a_codec_round_trip_where_the_bytes_are_gone() -> None:
    restored = decode_messages(encode_messages(_earlier_image_chat()))
    assert restored[3].tool_result.images[0].data is None
    kw = _claude()._build_kwargs(restored, None, 100)
    assert _thinking_texts(kw) == ["t3"]
    assert _tool_result_content(kw, 2) == "shot done"  # no image: nothing to send


def test_a_chat_without_an_earlier_image_replays_all_its_thinking() -> None:
    msgs = [
        Message.system("sys"),
        Message.user("one"),
        Message.assistant("hello", thinking=thinking("t1")),
        Message.user("two"),
    ]
    kw = _claude()._build_kwargs(msgs, None, 100)
    assert _thinking_texts(kw) == ["t1"]


def _unclosed_chat() -> list[Message]:
    """A turn that ended on a tool result (step limit or cancel) after a tool image."""
    return [
        Message.system("sys"),
        Message.user("zero"),
        Message.assistant("", thinking=thinking("lonely")),
        Message.user("one"),
        Message.assistant("", tool_calls=call("a").tool_calls, thinking=thinking("t1")),
        result("a", img(1)),
        Message.user("two"),
    ]


@pytest.mark.parametrize("cls", CLAUDES)
def test_an_unclosed_tool_loop_goes_without_thinking_and_never_sends_an_empty_message(cls) -> None:
    kw = _claude(cls)._build_kwargs(_unclosed_chat(), None, 100)
    assert "thinking" not in kw
    assert _thinking_texts(kw) == []
    assert all(m["content"] not in ("", []) for m in kw["messages"])
    # Derived from the history on every request: a closed loop gets thinking back.
    closed = _unclosed_chat()
    closed.insert(6, Message.assistant("done"))
    assert "thinking" in _claude(cls)._build_kwargs(closed, None, 100)


def test_thinking_off_is_byte_identical_apart_from_images() -> None:
    off = _claude(config={})
    with_images = off._build_kwargs(turn_with_images(img(1)), None, 100)
    without = off._build_kwargs(turn_with_images(), None, 100)
    assert "thinking" not in with_images and "thinking" not in without
    assert with_images["messages"][:-1] == without["messages"][:-1]


def _images_in(kwargs: dict[str, Any]) -> int:
    return sum(
        1
        for m in kwargs["messages"]
        if isinstance(m["content"], list)
        for b in m["content"]
        if b["type"] == "tool_result" and isinstance(b["content"], list)
        for c in b["content"]
        if c["type"] == "image"
    )


async def test_anthropic_retries_once_on_text_after_an_image_rejection_and_withholds() -> None:
    prov = _claude()
    rec = _Snap(side_effects=[make_bad_request("Could not process image")])
    prov.client.messages.create = rec  # type: ignore[method-assign]
    msgs = turn_with_images(img(1), img(2))
    await prov.complete(msgs)
    assert [_images_in(c) for c in rec.calls] == [2, 0]
    assert _tool_result_content(rec.calls[1]) == "shot done"
    assert all(im.withheld and im.data == B64 for im in msgs[3].tool_result.images)
    # The rest of the turn is image-free and matches the request that succeeded.
    assert _images_in(prov._build_kwargs(msgs, None, 100)) == 0
    assert not wire._NO_IMAGE_MODELS  # an Anthropic model is never remembered
    # A later image in this turn also stays out (the model was shown none this turn).
    more = [*msgs, call("c2"), result("c2", img(3))]
    assert _images_in(prov._build_kwargs(more, None, 100)) == 0


async def test_anthropic_stream_retries_on_text_too() -> None:
    final = _StubResponse(content=[_StubContentBlock("text", text="ok")], usage=None)
    rec = _SnapStream(
        [
            lambda: _StreamCM([], None, raise_on_enter=make_bad_request("image rejected")),
            lambda: _StreamCM(["ok"], final),
        ]
    )
    prov = _claude()
    prov.client.messages.stream = rec  # type: ignore[method-assign]
    msgs = turn_with_images(img(1))
    chunks = [c async for c in prov.stream(msgs)]
    assert chunks[-1].is_final
    assert [_images_in(c) for c in rec.calls] == [1, 0]
    assert msgs[3].tool_result.images[0].withheld


async def test_the_plan_provider_shares_the_retry() -> None:
    prov = _claude(AnthropicPlanTokenProvider)
    rec = _Snap(side_effects=[make_bad_request("image rejected")])
    prov.client.messages.create = rec  # type: ignore[method-assign]

    async def _noop() -> None:
        return None

    prov._before_request = _noop  # type: ignore[method-assign]
    await prov.complete(turn_with_images(img(1)))
    assert [_images_in(c) for c in rec.calls] == [1, 0]


# ====================================================================== OpenAI-format


def _chat_response(text: str = "ok") -> Any:
    msg = SimpleNamespace(content=text, tool_calls=None)
    return SimpleNamespace(choices=[SimpleNamespace(message=msg)], usage=None)


class _Create:
    """Stand-in for ``client.chat.completions.create``: records, then raises or returns."""

    def __init__(self, effects: list[Any] | None = None) -> None:
        self.calls: list[dict[str, Any]] = []
        self._effects = list(effects or [])

    async def __call__(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        effect = self._effects.pop(0) if self._effects else None
        if isinstance(effect, BaseException):
            raise effect
        if kwargs.get("stream"):
            return _chunks(effect if isinstance(effect, list) else [], self._tail_error(effect))
        return _chat_response()

    @staticmethod
    def _tail_error(effect: Any) -> None:
        return None


async def _chunks(texts: list[str], _: None):
    for t in texts or ["ok"]:
        delta = SimpleNamespace(content=t, tool_calls=None)
        yield SimpleNamespace(choices=[SimpleNamespace(delta=delta)], usage=None)


def _status(status: int, message: str = "bad request") -> openai.APIStatusError:
    request = httpx2.Request("POST", "http://test/v1/chat/completions")
    response = httpx2.Response(status, request=request, json={"error": {"message": message}})
    return openai.APIStatusError(message, response=response, body=None)


def _open_provider(cls, effects: list[Any] | None = None, **kw):
    prov = cls(model="m", api_key="x", **kw)
    prov._max_context_tokens_resolved = True
    create = _Create(effects)
    prov.client.chat.completions.create = create  # type: ignore[method-assign]
    return prov, create


def _image_parts(kwargs: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        p
        for m in kwargs["messages"]
        if isinstance(m.get("content"), list)
        for p in m["content"]
        if p.get("type") == "image_url"
    ]


@pytest.mark.parametrize("cls", [OpenAIProvider, OpenRouterProvider])
async def test_openai_format_sends_one_user_message_with_the_images(cls) -> None:
    prov, create = _open_provider(cls)
    msgs = [Message.user("go"), call("a", "b"), result("a", img(1)), result("b", img(2))]
    await prov.complete(msgs)
    out = create.calls[0]["messages"]
    assert [m["role"] for m in out] == ["user", "assistant", "tool", "tool", "user"]
    extra = out[-1]
    assert img(1).id in extra["content"][0]["text"] and img(2).id in extra["content"][0]["text"]
    assert [p["image_url"]["url"] for p in extra["content"][1:]] == [
        f"data:image/png;base64,{B64}"
    ] * 2
    assert out[2]["content"] == "shot done"  # the tool messages stay text


async def test_openai_without_images_sends_exactly_the_old_request() -> None:
    prov, create = _open_provider(OpenAIProvider)
    msgs = turn_with_images()
    await prov.complete(msgs)
    assert create.calls[0]["messages"] == [prov._to_api_message(m) for m in msgs]


async def test_openai_carries_only_the_latest_four_images_stored_or_not() -> None:
    prov, create = _open_provider(OpenAIProvider)
    await prov.complete(turn_with_images(*[img(i, stored=i % 2 == 0) for i in range(6)]))
    assert len(_image_parts(create.calls[0])) == 4


async def test_a_restored_chat_sends_no_images_and_does_not_fail() -> None:
    prov, create = _open_provider(OpenAIProvider)
    await prov.complete(decode_messages(encode_messages(turn_with_images(img(1)))))
    assert _image_parts(create.calls[0]) == []


@pytest.mark.parametrize("status", [400, 415, 422])
async def test_a_rejection_status_retries_once_without_images_and_remembers_the_model(
    status: int,
) -> None:
    prov, create = _open_provider(OpenAIProvider, [_status(status, "unsupported content")])
    msgs = turn_with_images(img(1))
    await prov.complete(msgs)
    assert [len(_image_parts(c)) for c in create.calls] == [1, 0]
    assert msgs[3].tool_result.content == "shot done"  # the placeholder line stays in content
    assert ("openai|" + str(prov.client.base_url), "m") in wire._NO_IMAGE_MODELS
    # The next request sends placeholders only, from its first call.
    await prov.complete(msgs)
    assert [len(_image_parts(c)) for c in create.calls] == [1, 0, 0]


@pytest.mark.parametrize("status", [401, 403, 404, 408, 409, 429, 500, 503, 529])
async def test_other_statuses_never_trigger_it(status: int) -> None:
    prov, create = _open_provider(OpenAIProvider, [_status(status, "image input rejected")])
    with pytest.raises(openai.APIStatusError):
        await prov.complete(turn_with_images(img(1)))
    assert len(create.calls) == 1 and not wire._NO_IMAGE_MODELS


async def test_a_timeout_never_marks_a_model_blind() -> None:
    prov, create = _open_provider(OpenAIProvider, [openai.APITimeoutError(request=_REQ)])
    with pytest.raises(openai.APITimeoutError):
        await prov.complete(turn_with_images(img(1)))
    assert len(create.calls) == 1 and not wire._NO_IMAGE_MODELS


async def test_only_the_turns_first_image_request_may_fall_back() -> None:
    prov, create = _open_provider(OpenAIProvider, [_status(400)])
    later = [*turn_with_images(img(1)), Message.assistant("seen")]
    with pytest.raises(openai.APIStatusError):
        await prov.complete(later)
    assert len(create.calls) == 1


async def test_openrouter_404_falls_back_only_when_it_names_image_input() -> None:
    prov, create = _open_provider(
        OpenRouterProvider, [_status(404, "No endpoints found that support image input")]
    )
    await prov.complete(turn_with_images(img(1)))
    assert [len(_image_parts(c)) for c in create.calls] == [1, 0]
    prov2, create2 = _open_provider(OpenRouterProvider, [_status(404, "model not found")])
    with pytest.raises(openai.APIStatusError):
        await prov2.complete(turn_with_images(img(2)))
    assert len(create2.calls) == 1
    # OpenAI itself gets no 404 carve-out.
    prov3, create3 = _open_provider(OpenAIProvider, [_status(404, "image input not found")])
    with pytest.raises(openai.APIStatusError):
        await prov3.complete(turn_with_images(img(3)))


async def test_openai_stream_retries_before_the_first_chunk_only() -> None:
    prov, create = _open_provider(OpenAIProvider, [_status(400, "bad image")])
    chunks = [c async for c in prov.stream(turn_with_images(img(1)))]
    assert chunks[-1].is_final
    assert [len(_image_parts(c)) for c in create.calls] == [1, 0]
    assert wire._NO_IMAGE_MODELS


async def test_openai_stream_failing_after_a_chunk_is_never_retried() -> None:
    prov, create = _open_provider(OpenAIProvider)

    async def broken(**kwargs: Any):
        create.calls.append(kwargs)

        async def gen():
            delta = SimpleNamespace(content="hel", tool_calls=None)
            yield SimpleNamespace(choices=[SimpleNamespace(delta=delta)], usage=None)
            raise _status(400, "late failure")

        return gen()

    prov.client.chat.completions.create = broken  # type: ignore[method-assign]
    seen: list[str] = []
    with pytest.raises(openai.APIStatusError):
        async for c in prov.stream(turn_with_images(img(1))):
            seen.append(c.content)
    assert seen == ["hel"] and len(create.calls) == 1 and not wire._NO_IMAGE_MODELS


# ====================================================================== Ollama


def _ollama(native: bool, **kw) -> OllamaProvider:
    p = OllamaProvider(model="llava", base_url="http://localhost:11434", native_api=native, **kw)
    p._max_context_tokens_resolved = True
    p._runtime_num_ctx = 8192

    async def _no_tools_recovery() -> bool:
        return False

    p.supports_tools = _no_tools_recovery  # type: ignore[method-assign]
    return p


def _http_error(status: int, text: str = "boom") -> httpx.HTTPStatusError:
    resp = httpx.Response(status, request=_REQ, text=text)
    return httpx.HTTPStatusError(f"Ollama returned {status}: {text}", request=_REQ, response=resp)


class _Native:
    def __init__(self, effects: list[Any] | None = None) -> None:
        self.bodies: list[dict[str, Any]] = []
        self._effects = list(effects or [])

    async def chat(self, base_url, body, headers=None):
        self.bodies.append(body)
        effect = self._effects.pop(0) if self._effects else None
        if isinstance(effect, BaseException):
            raise effect
        return {"message": {"content": "ok"}, "done": True}

    async def stream(self, base_url, body, headers=None):
        self.bodies.append(body)
        effect = self._effects.pop(0) if self._effects else None
        if isinstance(effect, BaseException):
            raise effect
        yield {"message": {"content": "ok"}, "done": True}


def _native_images(body: dict[str, Any]) -> list[str]:
    return [i for m in body["messages"] for i in m.get("images", [])]


@pytest.fixture
def native(monkeypatch) -> _Native:
    n = _Native()
    monkeypatch.setattr(ollama_api, "chat_native", n.chat)
    monkeypatch.setattr(ollama_api, "chat_stream_native", n.stream)
    return n


async def test_ollama_native_sends_the_images_in_an_images_array(native: _Native) -> None:
    p = _ollama(True)
    await p.complete(turn_with_images(img(1), img(2)))
    last = native.bodies[0]["messages"][-1]
    assert last["role"] == "user" and last["images"] == [B64, B64]
    assert img(1).id in last["content"]


async def test_ollama_native_complete_and_stream_share_the_shape(native: _Native) -> None:
    p = _ollama(True)
    await p.complete(turn_with_images(img(1)))
    _ = [c async for c in p.stream(turn_with_images(img(1)))]
    assert [_native_images(b) for b in native.bodies] == [[B64], [B64]]


async def test_ollama_native_without_images_has_no_extra_message(native: _Native) -> None:
    p = _ollama(True)
    msgs = turn_with_images()
    await p.complete(msgs)
    assert native.bodies[0]["messages"] == [p._to_native_message(m) for m in msgs]


async def test_ollama_500_falls_back_and_remembers_when_vision_is_unknown(
    native: _Native,
) -> None:
    native._effects = [_http_error(500, "missing data required for image input")]
    p = _ollama(True)
    await p.complete(turn_with_images(img(1)))
    assert [len(_native_images(b)) for b in native.bodies] == [1, 0]
    assert wire._NO_IMAGE_MODELS == {("ollama|http://localhost:11434/v1", "llava")}
    await p.complete(turn_with_images(img(1)))
    assert len(native.bodies) == 3 and _native_images(native.bodies[2]) == []


async def test_a_vision_reporting_model_falls_back_but_is_not_remembered(
    native: _Native, monkeypatch
) -> None:
    async def caps(base_url: str, model: str):
        return frozenset({"completion", "vision"})

    monkeypatch.setattr(ollama_api, "get_model_capabilities", caps)
    native._effects = [_http_error(400, "bad request")]
    p = _ollama(True)
    await p.complete(turn_with_images(img(1)))
    assert [len(_native_images(b)) for b in native.bodies] == [1, 0]
    assert not wire._NO_IMAGE_MODELS


async def test_a_model_whose_capabilities_lack_vision_gets_placeholders_from_the_start(
    native: _Native, monkeypatch
) -> None:
    async def caps(base_url: str, model: str):
        return frozenset({"completion", "tools"})

    monkeypatch.setattr(ollama_api, "get_model_capabilities", caps)
    p = _ollama(True)
    await p.complete(turn_with_images(img(1)))
    assert len(native.bodies) == 1 and _native_images(native.bodies[0]) == []
    assert not wire._NO_IMAGE_MODELS  # nothing failed, nothing to remember


async def test_capabilities_are_read_only_when_a_request_has_window_images(
    native: _Native, monkeypatch
) -> None:
    reads: list[str] = []

    async def caps(base_url: str, model: str):
        reads.append(model)
        return None

    monkeypatch.setattr(ollama_api, "get_model_capabilities", caps)
    p = _ollama(True)
    await p.complete(turn_with_images())
    assert reads == []
    await p.complete(turn_with_images(img(1)))
    assert reads == ["llava"]


async def test_ollama_connection_errors_and_timeouts_never_trigger(native: _Native) -> None:
    native._effects = [ConnectionError("Timeout calling Ollama at http://x")]
    p = _ollama(True)
    with pytest.raises(ConnectionError):
        await p.complete(turn_with_images(img(1)))
    assert len(native.bodies) == 1 and not wire._NO_IMAGE_MODELS


async def test_ollama_native_stream_retries_before_the_first_chunk(native: _Native) -> None:
    native._effects = [_http_error(500, "missing data required for image input")]
    p = _ollama(True)
    chunks = [c async for c in p.stream(turn_with_images(img(1)))]
    assert chunks[-1].is_final
    assert [len(_native_images(b)) for b in native.bodies] == [1, 0]


async def test_ollama_v1_stream_sends_image_url_parts(monkeypatch) -> None:
    bodies: list[dict[str, Any]] = []

    async def fake(base_url, body, headers=None, server_label="Ollama"):
        bodies.append(body)
        yield {"choices": [{"delta": {"content": "ok"}}]}

    monkeypatch.setattr(ollama_api, "chat_stream", fake)
    p = _ollama(False)
    _ = [c async for c in p.stream(turn_with_images(img(1)))]
    extra = bodies[0]["messages"][-1]
    assert extra["role"] == "user"
    assert extra["content"][1] == {
        "type": "image_url",
        "image_url": {"url": f"data:image/png;base64,{B64}"},
    }


async def test_ollama_v1_complete_sends_and_falls_back(monkeypatch) -> None:
    sent: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        sent.append(body)
        if len(sent) == 1:
            return httpx.Response(500, text="missing data required for image input")
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    real = httpx.AsyncClient
    monkeypatch.setattr(
        "the_one.llm.ollama_provider.httpx.AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(handler), **kw),
    )
    p = _ollama(False)
    out = await p.complete(turn_with_images(img(1)))
    assert out.content == "ok"
    counts = [len(_image_parts({"messages": b["messages"]})) for b in sent]
    assert counts == [1, 0]
