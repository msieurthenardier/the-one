"""Sortie 30 leg 1: each model's own output limit (the lookup, its caches, the older-model rule,
the plan providers' token order), the OpenAI-format per-request clamp and the Anthropic
non-streaming clamp."""

from __future__ import annotations

import asyncio
import json
import logging
from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2
import openai
import pytest

from the_one.llm import openrouter_api, output_limits
from the_one.llm.anthropic_plan_provider import AnthropicPlanProvider, AnthropicPlanTokenProvider
from the_one.llm.anthropic_provider import AnthropicProvider
from the_one.llm.base import ImageContent, Message, TextContent
from the_one.llm.model_catalog import _reset_for_tests
from the_one.llm.openai_provider import OpenAIProvider
from the_one.llm.openrouter_provider import OpenRouterProvider


@pytest.fixture(autouse=True)
def _catalog():
    _reset_for_tests(None)
    yield
    _reset_for_tests(None)


@pytest.fixture
def live(monkeypatch):
    """Use the real bounded live fetch (the autouse fixture stubs it to "unknown")."""
    monkeypatch.setattr(output_limits, "_fetch_live", output_limits._fetch_live_impl)


class _Retrieve:
    """A recording ``client.models.retrieve``."""

    def __init__(self, result: Any = None, *, exc: BaseException | None = None, hang=False):
        self.calls: list[str] = []
        self.auth_seen: list[Any] = []
        self._result = result
        self._exc = exc
        self._hang = hang
        self.client: Any = None

    async def __call__(self, model: str, **kw: Any) -> Any:
        self.calls.append(model)
        if self.client is not None:
            self.auth_seen.append(self.client.auth_token)
        if self._hang:
            await asyncio.sleep(30)
        if self._exc is not None:
            raise self._exc
        return self._result


def _anthropic(monkeypatch, model: str, retrieve: _Retrieve, api_key: str = "sk-a") -> Any:
    prov = AnthropicProvider(model=model, api_key=api_key)
    monkeypatch.setattr(prov.client.models, "retrieve", retrieve)
    return prov


def _listing(n: int | None) -> SimpleNamespace:
    return SimpleNamespace() if n is None else SimpleNamespace(max_tokens=n)


# ---------------------------------------------------------------- Anthropic: the sources


async def test_listing_wins_for_claude_fable_5_2(monkeypatch, live):
    retrieve = _Retrieve(_listing(128_000))
    prov = _anthropic(monkeypatch, "claude-fable-5-2", retrieve)
    assert await prov._resolve_output_limit() == 128_000
    assert retrieve.calls == ["claude-fable-5-2"]


async def test_catalog_when_the_listing_fails(monkeypatch, live):
    prov = _anthropic(monkeypatch, "claude-fable-5-2", _Retrieve(exc=RuntimeError("down")))
    assert await prov._resolve_output_limit() == 128_000


async def test_catalog_when_the_listing_lacks_the_field(monkeypatch, live):
    """Older SDKs in the pinned range have no ``max_tokens`` on ModelInfo: "unknown"."""
    prov = _anthropic(monkeypatch, "claude-fable-5-2", _Retrieve(_listing(None)))
    assert await prov._resolve_output_limit() == 128_000


async def test_default_when_both_miss(monkeypatch, live):
    prov = _anthropic(monkeypatch, "claude-zzz-9", _Retrieve(exc=RuntimeError("down")))
    assert await prov._resolve_output_limit() == 16_384


async def test_older_models_resolve_from_the_id_with_no_listing_call(monkeypatch, live):
    _reset_for_tests(
        {"output": {"anthropic": {"claude-3-5-haiku-20241022": 8_192, "claude-opus-4-1": 32_000}}},
        seed={},
    )
    for model, expected in [
        ("claude-3-5-haiku-20241022", 8_192),
        ("claude-opus-4-1", 16_384),
        ("claude-3-opus-20240229", 16_384),
        ("claude-sonnet-4-0", 16_384),
    ]:
        retrieve = _Retrieve(_listing(128_000))
        prov = _anthropic(monkeypatch, model, retrieve)
        assert await prov._resolve_output_limit() == expected, model
        assert retrieve.calls == [], model


@pytest.mark.parametrize("model", ["claude-sonnet-4-5", "claude-fable-5-2", "claude-opus-4-8"])
async def test_models_from_4_5_up_try_the_listing(monkeypatch, live, model):
    retrieve = _Retrieve(_listing(64_000))
    prov = _anthropic(monkeypatch, model, retrieve)
    assert await prov._resolve_output_limit() == 64_000
    assert retrieve.calls == [model]


async def test_an_unparseable_id_that_is_not_legacy_trusts_the_listing(monkeypatch, live):
    retrieve = _Retrieve(_listing(50_000))
    prov = _anthropic(monkeypatch, "claude-future-x", retrieve)
    assert await prov._resolve_output_limit() == 50_000


async def test_a_hanging_listing_falls_back_within_its_bound(monkeypatch, live):
    monkeypatch.setattr(output_limits, "LIVE_BOUND", 0.05)
    prov = _anthropic(monkeypatch, "claude-fable-5-2", _Retrieve(hang=True))
    loop = asyncio.get_running_loop()
    start = loop.time()
    assert await prov._resolve_output_limit() == 128_000
    assert loop.time() - start < 2


# ---------------------------------------------------------------- caches and the INFO line


async def test_a_cached_failure_makes_no_second_call_inside_the_ttl(monkeypatch, live):
    now = [1000.0]
    monkeypatch.setattr(output_limits, "_now", lambda: now[0])
    retrieve = _Retrieve(exc=RuntimeError("down"))
    prov = _anthropic(monkeypatch, "claude-fable-5-2", retrieve)
    await prov._resolve_output_limit()
    now[0] += output_limits.FAILURE_TTL - 1
    await prov._resolve_output_limit()
    assert len(retrieve.calls) == 1
    now[0] += 2  # past the TTL
    await prov._resolve_output_limit()
    assert len(retrieve.calls) == 2


async def test_a_success_is_cached_for_the_process(monkeypatch, live):
    retrieve = _Retrieve(_listing(128_000))
    prov = _anthropic(monkeypatch, "claude-fable-5-2", retrieve)
    await prov._resolve_output_limit()
    await prov._resolve_output_limit()
    assert len(retrieve.calls) == 1


async def test_the_cache_is_per_credential(monkeypatch, live):
    retrieve = _Retrieve(_listing(128_000))
    a = _anthropic(monkeypatch, "claude-fable-5-2", retrieve, api_key="sk-one")
    b = _anthropic(monkeypatch, "claude-fable-5-2", retrieve, api_key="sk-two")
    await a._resolve_output_limit()
    await b._resolve_output_limit()
    assert len(retrieve.calls) == 2


def test_the_cache_key_holds_no_secret(monkeypatch):
    prov = AnthropicProvider(model="claude-fable-5-2", api_key="sk-very-secret-key")
    assert "sk-very-secret-key" not in repr(prov._output_cache_key())
    token = AnthropicPlanTokenProvider(model="claude-fable-5-2", access_token="tok-very-secret")
    assert "tok-very-secret" not in repr(token._output_cache_key())


def test_a_fake_client_cannot_break_the_key():
    prov = AnthropicProvider(model="claude-fable-5-2", api_key="sk-x")
    prov.client = object()
    assert prov._output_cache_key()[1:3] == ("", "")


def test_plan_keys_use_the_config_id_and_fall_back_to_the_token():
    a = AnthropicPlanProvider(model="m", provider_config_id="cfg-1")
    b = AnthropicPlanProvider(model="m", provider_config_id="cfg-1")
    assert a._output_cache_key() == b._output_cache_key() == ("anthropic-plan", "cfg-1", "m")
    t = AnthropicPlanTokenProvider(model="m", access_token="tok")
    assert t._output_cache_key()[1] == output_limits.fingerprint("tok")


async def test_one_info_line_per_process_per_value_and_source(monkeypatch, live, caplog):
    caplog.set_level(logging.INFO, logger=output_limits.logger.name)
    retrieve = _Retrieve(_listing(128_000))
    prov = _anthropic(monkeypatch, "claude-fable-5-2", retrieve)
    for _ in range(3):
        await prov._resolve_output_limit()
    lines = [r.getMessage() for r in caplog.records if r.name == output_limits.logger.name]
    assert len(lines) == 1
    assert "claude-fable-5-2" in lines[0]
    assert "128000" in lines[0]
    assert "live listing" in lines[0]


async def test_info_line_names_each_source(monkeypatch, live, caplog):
    caplog.set_level(logging.INFO, logger=output_limits.logger.name)
    await _anthropic(
        monkeypatch, "claude-fable-5-2", _Retrieve(exc=RuntimeError("x"))
    )._resolve_output_limit()
    await _anthropic(
        monkeypatch, "claude-zzz-9", _Retrieve(exc=RuntimeError("x"))
    )._resolve_output_limit()
    await _anthropic(monkeypatch, "claude-3-opus-20240229", _Retrieve())._resolve_output_limit()
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "(catalog)" in text
    assert "(default)" in text
    assert "(older model)" in text


# ---------------------------------------------------------------- the plan providers


async def test_a_plan_provider_resolves_after_its_token_is_set(monkeypatch, live):
    retrieve = _Retrieve(_listing(128_000))
    prov = AnthropicPlanProvider(model="claude-fable-5-2", provider_config_id="cfg-1")
    monkeypatch.setattr(prov.client.models, "retrieve", retrieve)
    retrieve.client = prov.client

    async def before() -> None:
        prov.client.auth_token = "fresh-token"

    monkeypatch.setattr(prov, "_before_request", before)
    sent: list[dict] = []

    def stream(**kwargs: Any):
        sent.append(kwargs)
        return _StreamCM()

    monkeypatch.setattr(prov.client.messages, "stream", stream)
    [c async for c in prov.stream([Message.user("go")])]
    assert retrieve.auth_seen == ["fresh-token"]
    assert sent[0]["max_tokens"] == 128_000


class _AsyncTexts:
    def __aiter__(self):
        return self

    async def __anext__(self):
        raise StopAsyncIteration


class _StreamCM:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc: Any) -> bool:
        return False

    @property
    def text_stream(self):
        return _AsyncTexts()

    async def get_final_message(self) -> Any:
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text="ok")],
            stop_reason="end_turn",
            usage=SimpleNamespace(input_tokens=1, output_tokens=1),
        )


async def test_a_plan_provider_that_cannot_authenticate_raises_before_any_lookup(monkeypatch, live):
    retrieve = _Retrieve(_listing(128_000))
    prov = AnthropicPlanTokenProvider(model="claude-fable-5-2", access_token="")
    monkeypatch.setattr(prov.client.models, "retrieve", retrieve)
    with pytest.raises(Exception, match="no token"):
        [c async for c in prov.stream([Message.user("go")])]
    assert retrieve.calls == []


# ---------------------------------------------------------------- explicit caller values


async def test_an_explicit_value_is_sent_unchanged_with_no_lookup(monkeypatch, live):
    retrieve = _Retrieve(_listing(128_000))
    prov = _anthropic(monkeypatch, "claude-fable-5-2", retrieve)
    sent: list[dict] = []

    async def create(**kwargs: Any):
        sent.append(kwargs)
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text="ok")],
            stop_reason="end_turn",
            usage=SimpleNamespace(input_tokens=1, output_tokens=1),
        )

    monkeypatch.setattr(prov.client.messages, "create", create)
    await prov.complete([Message.user("go")], max_tokens=300)
    await prov.complete([Message.user("go")], max_tokens=50_000)
    assert [s["max_tokens"] for s in sent] == [300, 50_000]
    assert retrieve.calls == []


async def test_a_provider_with_no_known_limit_sends_16384(monkeypatch):
    sent: list[dict] = []

    async def create(**kwargs: Any):
        sent.append(kwargs)
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text="ok")],
            stop_reason="end_turn",
            usage=SimpleNamespace(input_tokens=1, output_tokens=1),
        )

    prov = AnthropicProvider(model="claude-test", api_key="sk")
    monkeypatch.setattr(prov.client.messages, "create", create)
    await prov.complete([Message.user("go")])
    assert sent[0]["max_tokens"] == 16_384


# ---------------------------------------------------------------- OpenAI and OpenRouter limits


def test_openai_uses_the_catalog_then_16384():
    _reset_for_tests({"output": {"openai": {"gpt-5": 128_000}}}, seed={})
    assert output_limits.openai_limit("gpt-5.1") == 128_000
    assert output_limits.openai_limit("unknown-model") == 16_384


async def test_openrouter_ignores_a_catalog_hit_for_the_same_id():
    _reset_for_tests({"output": {"openai": {"some/model": 99_999}}}, seed={})
    prov = OpenRouterProvider(model="some/model", api_key="k")
    assert await prov._resolve_output_limit() == 16_384
    prov._listed_output_limit = 450_000
    assert await prov._resolve_output_limit() == 450_000


# ---------------------------------------------------------------- AC10: the clamp


def _recording(captured: list[dict]):
    def handler(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        captured.append(body)
        if body.get("stream"):
            sse = (
                'data: {"choices": [{"index": 0, "delta": {"content": "ok"}}]}\n\n'
                'data: {"choices": [], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}\n\n'
                "data: [DONE]\n\n"
            )
            return httpx2.Response(200, text=sse, headers={"content-type": "text/event-stream"})
        return httpx2.Response(
            200,
            json={
                "id": "c",
                "object": "chat.completion",
                "created": 0,
                "model": "m",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": "ok"},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            },
        )

    return handler


def _or_provider(
    captured: list[dict], *, context: int | None, listed: int | None
) -> OpenRouterProvider:
    prov = OpenRouterProvider(model="x-ai/grok", api_key="k")
    prov.client = openai.AsyncOpenAI(
        api_key="k",
        base_url="http://test/v1",
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(_recording(captured))),
    )
    prov._max_context_tokens_resolved = True
    prov._listed_output_limit = listed
    if context is not None:
        prov.max_context_tokens = context
        prov.context_window_known = True
    return prov


async def test_a_long_prompt_is_clamped_to_what_fits():
    captured: list[dict] = []
    prov = _or_provider(captured, context=500_000, listed=450_000)
    await prov.complete([Message.user("x" * 348_000)])
    body = captured[0]
    estimate = output_limits.estimate_prompt_tokens(body["messages"], None, prov.bytes_per_token)
    assert estimate > 90_000
    assert body["max_tokens"] == 500_000 - estimate - 1_024
    assert body["max_tokens"] < 450_000


async def test_a_short_prompt_sends_the_full_listed_limit():
    captured: list[dict] = []
    prov = _or_provider(captured, context=500_000, listed=450_000)
    await prov.complete([Message.user("hi")])
    assert captured[0]["max_tokens"] == 450_000


async def test_no_listed_limit_sends_16384_under_the_clamp():
    captured: list[dict] = []
    prov = _or_provider(captured, context=500_000, listed=None)
    await prov.complete([Message.user("hi")])
    assert captured[0]["max_tokens"] == 16_384
    # And a prompt that leaves less room than that is clamped below it.
    captured.clear()
    prov = _or_provider(captured, context=20_000, listed=None)
    await prov.complete([Message.user("x" * 40_000)])
    assert captured[0]["max_tokens"] < 16_384


async def test_an_unknown_context_window_sends_the_limit_unclamped():
    captured: list[dict] = []
    prov = _or_provider(captured, context=None, listed=450_000)
    await prov.complete([Message.user("x" * 348_000)])
    assert captured[0]["max_tokens"] == 450_000


async def test_the_floor_holds_when_the_prompt_nearly_fills_the_window():
    captured: list[dict] = []
    prov = _or_provider(captured, context=10_000, listed=None)
    await prov.complete([Message.user("x" * 80_000)])
    assert captured[0]["max_tokens"] == 1_024


async def test_streaming_is_clamped_too():
    captured: list[dict] = []
    prov = _or_provider(captured, context=20_000, listed=None)
    chunks = [c async for c in prov.stream([Message.user("x" * 40_000)])]
    assert chunks[-1].is_final
    assert captured[0]["stream"] is True
    assert captured[0]["max_tokens"] < 16_384


async def test_an_explicit_value_is_never_clamped():
    captured: list[dict] = []
    prov = _or_provider(captured, context=10_000, listed=None)
    await prov.complete([Message.user("x" * 80_000)], max_tokens=300)
    assert captured[0]["max_tokens"] == 300


async def test_a_one_megabyte_image_counts_as_2000_tokens_not_text():
    one_mb = "A" * 1_000_000
    msg = Message.user(
        [TextContent(text="look"), ImageContent(media_type="image/png", data=one_mb)]
    )
    captured: list[dict] = []
    prov = _or_provider(captured, context=500_000, listed=450_000)
    await prov.complete([msg])
    body = captured[0]
    assert body["max_tokens"] == 450_000  # not floored: the base64 never counted as text
    estimate = output_limits.estimate_prompt_tokens(body["messages"], None, prov.bytes_per_token)
    text_only = output_limits.estimate_prompt_tokens(
        [{"role": "user", "content": [{"type": "text", "text": "look"}]}], None, 4.0
    )
    assert estimate - 2_000 <= text_only + 100


def test_the_estimate_matches_its_formula():
    msgs = [{"role": "user", "content": "x" * 400}]
    size = len(json.dumps([msgs, []]).encode())
    import math

    assert output_limits.estimate_prompt_tokens(msgs, None, 4.0) == math.ceil(size / 4.0 * 1.15)


async def test_one_listing_pass_resolves_the_context_and_the_listed_limit(monkeypatch):
    calls: list[int] = []

    async def list_models(base_url, api_key):
        calls.append(1)
        return [
            SimpleNamespace(
                id="x-ai/grok",
                context_length=500_000,
                top_provider={"max_completion_tokens": 450_000},
            )
        ]

    monkeypatch.setattr(openrouter_api, "list_models", list_models)
    prov = OpenRouterProvider(model="x-ai/grok", api_key="k")
    await prov._resolve_max_context_tokens_if_needed()
    assert len(calls) == 1
    assert prov.max_context_tokens == 500_000
    assert prov.context_window_known
    assert prov._listed_output_limit == 450_000


async def test_a_listing_entry_without_top_provider_is_fine(monkeypatch):
    async def list_models(base_url, api_key):
        return [openrouter_api.OpenRouterModelEntry(id="m", context_length=1000)]

    monkeypatch.setattr(openrouter_api, "list_models", list_models)
    prov = OpenRouterProvider(model="m", api_key="k")
    await prov._resolve_max_context_tokens_if_needed()
    assert prov._listed_output_limit is None
    assert prov.max_context_tokens == 1000


async def test_a_hanging_openrouter_listing_falls_back_within_its_bound(monkeypatch):
    async def list_models(base_url, api_key):
        await asyncio.sleep(30)

    monkeypatch.setattr(openrouter_api, "list_models", list_models)
    monkeypatch.setattr(output_limits, "OPENROUTER_LISTING_BOUND", 0.05)
    prov = OpenRouterProvider(model="m", api_key="k")
    loop = asyncio.get_running_loop()
    start = loop.time()
    await prov._resolve_max_context_tokens_if_needed()
    assert loop.time() - start < 2
    assert prov._max_context_tokens_resolved
    assert not prov.context_window_known
    assert await prov._resolve_output_limit() == 16_384


async def test_the_openai_provider_clamps_with_a_known_catalog_window():
    captured: list[dict] = []
    prov = OpenAIProvider(model="gpt-4o", api_key="k")
    prov.client = openai.AsyncOpenAI(
        api_key="k",
        base_url="http://test/v1",
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(_recording(captured))),
    )
    prov.max_context_tokens = 20_000
    prov.context_window_known = True
    prov._max_context_tokens_resolved = True
    await prov.complete([Message.user("x" * 40_000)])
    assert captured[0]["max_tokens"] < 16_384


# ---------------------------------------------------------------- AC11: the non-streaming clamp


def _real_client(captured: list[dict]) -> anthropic.AsyncAnthropic:
    def handler(request: httpx2.Request) -> httpx2.Response:
        captured.append(json.loads(request.content))
        return httpx2.Response(
            200,
            json={
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "model": "m",
                "content": [{"type": "text", "text": "ok"}],
                "stop_reason": "end_turn",
                "stop_sequence": None,
                "usage": {"input_tokens": 1, "output_tokens": 1},
            },
        )

    return anthropic.AsyncAnthropic(
        api_key="sk-test", http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    )


async def test_complete_clamps_a_128000_limit_to_the_sdk_ceiling(monkeypatch):
    captured: list[dict] = []

    async def fake_live(fetch, bound):
        return 128_000

    monkeypatch.setattr(output_limits, "_fetch_live", fake_live)
    prov = AnthropicProvider(model="claude-fable-5-2", api_key="sk-test")
    prov.client = _real_client(captured)
    await prov.complete([Message.user("go")])  # the SDK's own check runs: no ValueError
    assert captured[0]["max_tokens"] == 21_333


async def test_the_sdk_refuses_one_token_more(monkeypatch):
    """Negative control: 21,334 raises on the very same client, so the clamp is not vacuous."""
    captured: list[dict] = []
    client = _real_client(captured)
    with pytest.raises(ValueError):
        await client.messages.create(
            model="claude-fable-5-2",
            max_tokens=21_334,
            messages=[{"role": "user", "content": "go"}],
        )
    assert captured == []
    await client.messages.create(
        model="claude-fable-5-2", max_tokens=21_333, messages=[{"role": "user", "content": "go"}]
    )
    assert captured[0]["max_tokens"] == 21_333


async def test_an_id_in_the_sdks_map_sends_the_models_8192_ceiling(monkeypatch):
    captured: list[dict] = []
    prov = AnthropicProvider(model="claude-opus-4-20250514", api_key="sk-test")
    prov.client = _real_client(captured)
    await prov.complete([Message.user("go")])
    assert captured[0]["max_tokens"] == 8_192


async def test_stream_is_unaffected_by_the_non_streaming_clamp(monkeypatch):
    async def fake_live(fetch, bound):
        return 128_000

    monkeypatch.setattr(output_limits, "_fetch_live", fake_live)
    prov = AnthropicProvider(model="claude-fable-5-2", api_key="sk-test")
    sent: list[dict] = []

    def stream(**kwargs: Any):
        sent.append(kwargs)
        return _StreamCM()

    monkeypatch.setattr(prov.client.messages, "stream", stream)
    [c async for c in prov.stream([Message.user("go")])]
    assert sent[0]["max_tokens"] == 128_000
