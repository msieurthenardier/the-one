"""What the Claude and OpenAI SDKs actually send (sortie 33 DD1, DD3, DD3a, DD4).

Premise tests for the private ``_custom_headers`` reset in ``the_one/llm/_sdk_clients.py``:
each asserts the headers on the request, so an SDK change fails here.
"""

from __future__ import annotations

import json

import pytest

from tests._sdk_wire import anthropic_ok, capture_sdk_requests, openai_ok
from the_one.db.models import LLMProviderConfig
from the_one.llm import plan_credentials
from the_one.llm._sdk_clients import NO_CREDENTIAL_PLACEHOLDER
from the_one.llm.anthropic_plan_provider import (
    AnthropicPlanProvider,
    AnthropicPlanTokenProvider,
    PlanTokenMissingError,
)
from the_one.llm.anthropic_provider import AnthropicProvider
from the_one.llm.base import Message
from the_one.llm.model_listing import list_models_for_provider
from the_one.llm.openai_provider import OpenAIProvider
from the_one.llm.openrouter_provider import _APP_NAME, _APP_URL, OpenRouterProvider

LEAK = "Authorization: Bearer LEAK"


@pytest.fixture
def hostile_env(monkeypatch, tmp_path):
    """Every environment credential the Claude SDK knows, a profile that does not exist and
    a custom ``Authorization`` header."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "env-api-key")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "env-auth-token")
    monkeypatch.setenv("ANTHROPIC_PROFILE", "no-such-profile")
    monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", str(tmp_path / "no-such-dir"))
    monkeypatch.setenv("ANTHROPIC_CUSTOM_HEADERS", LEAK)
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)


async def _send(provider, mode: str, **kwargs) -> None:
    messages = [Message.user("hi")]
    if mode == "complete":
        reply = await provider.complete(messages, max_tokens=16, **kwargs)
        assert reply.content == "ok"
    else:
        chunks = [c async for c in provider.stream(messages, max_tokens=16, **kwargs)]
        assert "".join(c.content for c in chunks) == "ok"


class _Source:
    def __init__(self, *tokens: str) -> None:
        self.tokens = list(tokens)

    async def get_access_token(self) -> str:
        return self.tokens.pop(0)


# ── DD1: no Claude request carries temperature ──────────────────────────


@pytest.mark.parametrize("mode", ["complete", "stream"])
@pytest.mark.parametrize(
    "make",
    [
        lambda: AnthropicProvider(model="claude-haiku-4-5", api_key="sk-test"),
        lambda: AnthropicPlanProvider(model="claude-haiku-4-5", access_token="tok"),
        lambda: AnthropicPlanTokenProvider(model="claude-haiku-4-5", access_token="tok"),
    ],
    ids=["anthropic", "anthropic-plan", "anthropic-plan-token"],
)
async def test_claude_sends_one_request_without_temperature(monkeypatch, make, mode):
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    sent = capture_sdk_requests(monkeypatch, anthropic_ok)
    await _send(make(), mode, temperature=0.0)
    (request,) = sent
    assert request.url.path == "/v1/messages"
    assert request.headers["anthropic-version"] == "2026-10-21"
    assert "temperature" not in json.loads(request.content)


# ── DD3, DD3a, DD4: Claude credentials ──────────────────────────────────


def _assert_bearer(request, token: str) -> None:
    assert request.headers.get_list("authorization") == [f"Bearer {token}"]
    assert "x-api-key" not in request.headers


@pytest.mark.parametrize("mode", ["complete", "stream"])
async def test_plan_requests_carry_only_the_plan_token_across_a_rotation(
    monkeypatch, hostile_env, mode
):
    source = _Source("plan-one", "plan-two")
    monkeypatch.setattr(plan_credentials, "get_credential_source", lambda _id: source)
    sent = capture_sdk_requests(monkeypatch, anthropic_ok)
    provider = AnthropicPlanProvider(model="claude-haiku-4-5", provider_config_id="p1")
    await _send(provider, mode)
    await _send(provider, mode)
    assert len(sent) == 2
    _assert_bearer(sent[0], "plan-one")
    _assert_bearer(sent[1], "plan-two")
    assert sent[1].headers["anthropic-beta"] == "oauth-2025-04-20"


@pytest.mark.parametrize("mode", ["complete", "stream"])
async def test_plan_token_requests_carry_only_the_plan_token(monkeypatch, hostile_env, mode):
    sent = capture_sdk_requests(monkeypatch, anthropic_ok)
    provider = AnthropicPlanTokenProvider(model="claude-haiku-4-5", access_token="pasted")
    await _send(provider, mode)
    (request,) = sent
    _assert_bearer(request, "pasted")
    assert request.headers["anthropic-beta"] == "oauth-2025-04-20"


@pytest.mark.parametrize("mode", ["complete", "stream"])
@pytest.mark.parametrize("token", [None, ""])
async def test_a_plan_provider_with_no_token_constructs_and_sends_nothing(
    monkeypatch, hostile_env, mode, token
):
    sent = capture_sdk_requests(monkeypatch, anthropic_ok)
    provider = AnthropicPlanProvider(model="claude-haiku-4-5", access_token=token)
    assert provider.client.auth_token == NO_CREDENTIAL_PLACEHOLDER
    with pytest.raises(plan_credentials.ReauthRequiredError):
        await _send(provider, mode)
    pasted = AnthropicPlanTokenProvider(model="claude-haiku-4-5", access_token=token)
    with pytest.raises(PlanTokenMissingError):
        await _send(pasted, mode)
    assert sent == []


@pytest.mark.parametrize("stored, expected", [("sk-stored", "sk-stored"), (None, "env-api-key")])
async def test_an_api_key_provider_sends_its_key(monkeypatch, hostile_env, stored, expected):
    sent = capture_sdk_requests(monkeypatch, anthropic_ok)
    await _send(AnthropicProvider(model="claude-haiku-4-5", api_key=stored), "complete")
    _assert_bearer(sent[0], expected)


async def test_a_keyless_api_key_provider_sends_the_placeholder(monkeypatch, hostile_env):
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    sent = capture_sdk_requests(monkeypatch, anthropic_ok)
    await _send(AnthropicProvider(model="claude-haiku-4-5"), "complete")
    _assert_bearer(sent[0], NO_CREDENTIAL_PLACEHOLDER)


# ── OpenAI and OpenRouter ───────────────────────────────────────────────


@pytest.fixture
def hostile_openai_env(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "env-openai-key")
    monkeypatch.setenv("OPENAI_CUSTOM_HEADERS", LEAK)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)


def _openrouter(key: str | None) -> OpenRouterProvider:
    provider = OpenRouterProvider(model="m", api_key=key)
    # The context resolver reads the model listing over httpx; keep it off.
    provider._max_context_tokens_resolved = True
    return provider


@pytest.mark.parametrize("mode", ["complete", "stream"])
@pytest.mark.parametrize(
    "key, expected", [(None, OpenRouterProvider._NO_KEY_PLACEHOLDER), ("sk-or", "sk-or")]
)
async def test_openrouter_sends_its_own_key_and_headers(
    monkeypatch, hostile_openai_env, mode, key, expected
):
    sent = capture_sdk_requests(monkeypatch, openai_ok)
    await _send(_openrouter(key), mode)
    (request,) = sent
    assert request.headers.get_list("authorization") == [f"Bearer {expected}"]
    assert request.headers["http-referer"] == _APP_URL
    assert request.headers["x-title"] == _APP_NAME
    assert "temperature" in json.loads(request.content)


async def test_openai_sends_its_own_key(monkeypatch, hostile_openai_env):
    sent = capture_sdk_requests(monkeypatch, openai_ok)
    await _send(OpenAIProvider(model="gpt-4o", api_key="sk-mine"), "complete")
    assert sent[0].headers.get_list("authorization") == ["Bearer sk-mine"]


# ── Model listing builds its own clients ────────────────────────────────


@pytest.mark.parametrize(
    "type_, key, expected",
    [
        ("openai", "sk-mine", "sk-mine"),
        ("anthropic", "sk-mine", "sk-mine"),
        ("anthropic", None, "env-api-key"),
        ("anthropic-plan-token", "pasted", "pasted"),
        ("anthropic-plan", None, "plan-one"),
    ],
)
async def test_model_listing_ignores_custom_headers(
    monkeypatch, hostile_env, hostile_openai_env, type_, key, expected
):
    monkeypatch.setattr(plan_credentials, "get_credential_source", lambda _id: _Source("plan-one"))
    handler = openai_ok if type_ == "openai" else anthropic_ok
    sent = capture_sdk_requests(monkeypatch, handler)
    base = "https://api.openai.com/v1" if type_ == "openai" else "https://api.anthropic.com"
    provider = LLMProviderConfig(id="p1", name="P", type=type_, base_url=base, api_key=key)
    assert await list_models_for_provider(provider) == []
    (request,) = sent
    assert request.headers.get_list("authorization") == [f"Bearer {expected}"]
    if type_.startswith("anthropic-plan"):
        assert request.headers["anthropic-beta"] == "oauth-2025-04-20"
