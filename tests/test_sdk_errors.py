"""SDK-raised errors, produced at the transport, still reach the right strip, translation or
fallback (sortie 33 DD12)."""

from __future__ import annotations

import json

import anthropic
import httpx2
import openai
import pytest

from tests._sdk_wire import anthropic_ok, capture_sdk_requests, openai_ok
from tests.test_image_providers import img, turn_with_images
from the_one.llm import _image_wire
from the_one.llm import anthropic_provider as ap
from the_one.llm.anthropic_plan_provider import (
    AnthropicPlanTokenProvider,
    PlanRequestRefusedError,
    PlanTokenRejectedError,
)
from the_one.llm.anthropic_provider import AnthropicProvider
from the_one.llm.base import Message
from the_one.llm.openai_provider import OpenAIProvider
from the_one.llm.openrouter_provider import OpenRouterProvider

MODES = pytest.mark.parametrize("mode", ["complete", "stream"])
_TOOL = {"name": "f", "description": "d", "parameters": {"type": "object", "properties": {}}}
# The SDKs retry 429 and 5xx by themselves; this header turns that off.
_NO_RETRY = {"x-should-retry": "false"}


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for name in ("ANTHROPIC_BASE_URL", "OPENAI_BASE_URL", "THE_ONE_ANTHROPIC_EXTENDED_THINKING"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(ap, "_NO_THINKING_MODELS", set())
    _image_wire._NO_IMAGE_MODELS.clear()
    yield
    _image_wire._NO_IMAGE_MODELS.clear()


async def _send(provider, mode: str, messages=None, tools=None) -> None:
    messages = messages or [Message.user("hi")]
    if mode == "complete":
        await provider.complete(messages, tools=tools, max_tokens=16)
    else:
        [c async for c in provider.stream(messages, tools=tools, max_tokens=16)]


def _replies(monkeypatch, ok, *errors) -> list[httpx2.Request]:
    """Answer with ``errors`` (``httpx2.Response`` kwargs) in turn, then succeed."""
    queue = list(errors)

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(**queue.pop(0)) if queue else ok(request)

    return capture_sdk_requests(monkeypatch, handler)


def _claude_error(status: int, message: str, kind: str = "invalid_request_error") -> dict:
    body = {"type": "error", "error": {"type": kind, "message": message}}
    return {"status_code": status, "json": body, "headers": _NO_RETRY}


# ── Claude ──────────────────────────────────────────────────────────────


@MODES
async def test_a_tools_index_400_names_the_tool(monkeypatch, mode):
    _replies(monkeypatch, anthropic_ok, _claude_error(400, "tools.0.custom.input_schema: bad"))
    provider = AnthropicProvider(model="claude-haiku-4-5", api_key="k")
    with pytest.raises(anthropic.BadRequestError, match="rejected tool 'f'"):
        await _send(provider, mode, tools=[_TOOL])


@MODES
async def test_a_thinking_400_is_stripped(monkeypatch, mode):
    error = _claude_error(400, "adaptive thinking is not supported on this model")
    sent = _replies(monkeypatch, anthropic_ok, error)
    config = {"thinking_enabled": True}
    provider = AnthropicProvider(model="claude-test", api_key="k", config=config)
    await _send(provider, mode)
    first, second = (json.loads(r.content) for r in sent)
    assert "thinking" in first and "thinking" not in second


@MODES
async def test_a_cache_control_400_is_stripped(monkeypatch, mode):
    error = _claude_error(400, "cache_control: Extra inputs are not permitted")
    sent = _replies(monkeypatch, anthropic_ok, error)
    await _send(AnthropicProvider(model="claude-haiku-4-5", api_key="k"), mode)
    first, second = (json.loads(r.content) for r in sent)
    assert "cache_control" in first and "cache_control" not in second


@MODES
@pytest.mark.parametrize(
    "error, translated",
    [
        (_claude_error(429, "Error", "rate_limit_error"), PlanRequestRefusedError),
        (_claude_error(401, "invalid x-api-key", "authentication_error"), PlanTokenRejectedError),
    ],
    ids=["bare-429", "401"],
)
async def test_plan_errors_are_translated(monkeypatch, mode, error, translated):
    _replies(monkeypatch, anthropic_ok, error)
    provider = AnthropicPlanTokenProvider(model="claude-haiku-4-5", access_token="tok")
    with pytest.raises(translated):
        await _send(provider, mode)


# ── OpenAI and OpenRouter keep the body in the error text ───────────────

_BODIES = {
    "metadata.raw": {
        "json": {
            "error": {
                "message": "Provider returned error",
                "code": 400,
                "metadata": {"raw": "prompt is too long", "provider_name": "X"},
            }
        }
    },
    "detail": {"json": {"detail": "maximum context length exceeded"}},
    "error-string": {"json": {"error": "model not loaded"}},
    "plain-text": {"text": "upstream exploded"},
}


def _openai_family(cls) -> OpenAIProvider:
    provider = cls(model="gpt-4o", api_key="k")
    provider._max_context_tokens_resolved = True
    return provider


@MODES
@pytest.mark.parametrize(
    "cls, body",
    [
        *(pytest.param(OpenAIProvider, b, id=f"openai-{name}") for name, b in _BODIES.items()),
        pytest.param(OpenRouterProvider, _BODIES["metadata.raw"], id="openrouter-metadata.raw"),
    ],
)
async def test_status_errors_carry_the_body(monkeypatch, mode, cls, body):
    error = {"status_code": 400, **body}
    _replies(monkeypatch, openai_ok, error, error)
    provider = _openai_family(cls)
    # What the SDK raises on its own: the type, status and body we must not change.
    with pytest.raises(openai.APIStatusError) as plain:
        await provider.client.chat.completions.create(model="m", messages=[])

    with pytest.raises(openai.APIStatusError) as raised:
        await _send(provider, mode)

    whole = body["json"] if "json" in body else body["text"]
    expected = f"Error code: 400 - {whole}" if "json" in body else whole
    assert str(raised.value) == expected == raised.value.message
    assert type(raised.value) is type(plain.value) is openai.BadRequestError
    assert raised.value.status_code == 400
    assert raised.value.body == plain.value.body


def _openrouter_error(raw: str) -> dict:
    error = {"message": "Provider returned error", "code": 400, "metadata": {"raw": raw}}
    return {"status_code": 400, "json": {"error": error}}


def _has_image(request: httpx2.Request) -> bool:
    return b'"image_url"' in request.content


@MODES
async def test_an_upstream_context_length_400_keeps_the_images(monkeypatch, mode):
    error = _openrouter_error("This endpoint's maximum context length is 8192 tokens")
    sent = _replies(monkeypatch, openai_ok, error)
    provider = _openai_family(OpenRouterProvider)
    with pytest.raises(openai.BadRequestError, match="maximum context length"):
        await _send(provider, mode, messages=turn_with_images(img(1)))
    assert [_has_image(r) for r in sent] == [True]
    assert not _image_wire._NO_IMAGE_MODELS


@MODES
async def test_an_upstream_image_refusal_still_strips_the_images(monkeypatch, mode):
    error = _openrouter_error("This model does not support image input")
    sent = _replies(monkeypatch, openai_ok, error)
    provider = _openai_family(OpenRouterProvider)
    await _send(provider, mode, messages=turn_with_images(img(1)))
    assert [_has_image(r) for r in sent] == [True, False]
    assert _image_wire._NO_IMAGE_MODELS
