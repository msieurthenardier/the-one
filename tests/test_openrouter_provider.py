"""Tests for OpenRouterProvider."""

from __future__ import annotations

import copy
import logging

import httpx
import httpx2
import pytest

from tests.fixtures.tool_schemas import PRESS_KEY_INPUT_SCHEMA
from the_one.llm.base import ImageContent, Message, Role, TextContent

# Leg-01 ``press_key`` fixture (top-level ``anyOf`` is the #122 trigger the
# leg-01 sanitizer flattens), shared across the conformance suite via
# ``tests/fixtures/tool_schemas.py`` (DD6).


def _press_key_tool_def() -> dict:
    """Canonical tool_def whose ``parameters`` is the press_key schema."""
    return {
        "name": "press_key",
        "description": "Press a key in a browser tab.",
        "parameters": copy.deepcopy(PRESS_KEY_INPUT_SCHEMA),
    }


class TestToolSchemaAnthropicSanitize:
    """Leg 03: the OpenRouter ``tool_schema`` override sanitizes tool
    ``parameters`` for ``anthropic/*`` routes only (the leg-01 kernel,
    gated by the model slug). ``tool_schema`` is pure and synchronous —
    construct the provider directly, no network.

    This single override is the shared chokepoint for both ``complete()``
    (``openai_provider.py:130``) and ``stream()`` (``:182``) — wiring it
    once covers both entry points.
    """

    def test_anthropic_route_sanitizes(self):
        """press_key anyOf → no top-level anyOf, type:object."""
        from the_one.llm.openrouter_provider import OpenRouterProvider

        prov = OpenRouterProvider(model="anthropic/claude-3.5-haiku", api_key="x")
        result = prov.tool_schema(_press_key_tool_def())

        params = result["function"]["parameters"]
        assert "anyOf" not in params, "top-level anyOf must be flattened on the anthropic route"
        assert params["type"] == "object"
        # The flattened shape still carries the original properties.
        assert set(params["properties"]) == {"wcId", "name", "key", "modifiers"}

    def test_non_anthropic_route_untouched(self):
        """A non-anthropic slug (openai/gpt-4o) preserves the top-level
        anyOf — the sanitizer does not run, schemas pass verbatim."""
        from the_one.llm.openrouter_provider import OpenRouterProvider

        prov = OpenRouterProvider(model="openai/gpt-4o", api_key="x")
        result = prov.tool_schema(_press_key_tool_def())

        params = result["function"]["parameters"]
        # Untouched: identical to the input schema, anyOf preserved.
        assert params == PRESS_KEY_INPUT_SCHEMA
        assert params["anyOf"] == [{"required": ["name"]}, {"required": ["key"]}]

    def test_non_mutation_of_caller_parameters(self):
        """DD2: after tool_schema(...), the caller's original
        ``tool_def['parameters']`` is is-identical and byte-unchanged."""
        from the_one.llm.openrouter_provider import OpenRouterProvider

        prov = OpenRouterProvider(model="anthropic/claude-3.5-haiku", api_key="x")
        tool_def = _press_key_tool_def()
        original_params = tool_def["parameters"]
        original_snapshot = copy.deepcopy(original_params)

        result = prov.tool_schema(tool_def)

        # Same object identity (base builds a fresh dict but assigns the same
        # parameters object; the override reassigns the fresh dict's key to the
        # sanitizer's deep-copied output, leaving the caller's object alone).
        assert tool_def["parameters"] is original_params
        # Byte-unchanged: the sanitizer's flattening did not leak back.
        assert tool_def["parameters"] == original_snapshot
        # And the returned (sanitized) parameters are a distinct object.
        assert result["function"]["parameters"] is not original_params

    def test_unsanitizable_falls_back_no_raise_and_warns(self, caplog):
        """An anthropic/* route converting a genuinely-unsanitizable schema
        (top-level bare ``$ref``) must NOT propagate UnsanitizableToolSchema;
        it returns the ORIGINAL parameters (so the request 400s at the API
        exactly as today) AND emits a WARN naming the tool."""
        from the_one.llm.openrouter_provider import OpenRouterProvider

        prov = OpenRouterProvider(model="anthropic/claude-3.5-haiku", api_key="x")
        bad_params = {"$ref": "#/$defs/Thing"}
        tool_def = {
            "name": "lookup_thing",
            "description": "A tool with an unsanitizable bare $ref schema.",
            "parameters": copy.deepcopy(bad_params),
        }

        with caplog.at_level(logging.WARNING, logger="the_one.llm.openrouter_provider"):
            # Must return normally — no exception escapes.
            result = prov.tool_schema(tool_def)

        # Falls back to the original (un-sanitized) parameters.
        assert result["function"]["parameters"] == bad_params
        # A WARN naming the tool was emitted on the module logger.
        warnings = [
            r
            for r in caplog.records
            if r.name == "the_one.llm.openrouter_provider" and r.levelno == logging.WARNING
        ]
        assert warnings, "expected a WARN on the unsanitizable fallback path"
        assert "lookup_thing" in warnings[0].getMessage()

    def test_clean_schema_near_no_op(self):
        """A flat-object schema on an anthropic/* route passes through with
        substance intact (type:object, properties unchanged). No combinator
        here, so no merge note is added — assert on properties, not whole-dict
        equality (a flattened schema may gain a merge note in general)."""
        from the_one.llm.openrouter_provider import OpenRouterProvider

        prov = OpenRouterProvider(model="anthropic/claude-sonnet-4.6", api_key="x")
        clean = {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "search text"},
                "limit": {"type": "integer"},
            },
            "required": ["query"],
        }
        tool_def = {
            "name": "search",
            "description": "Search.",
            "parameters": copy.deepcopy(clean),
        }
        result = prov.tool_schema(tool_def)

        params = result["function"]["parameters"]
        assert params["type"] == "object"
        assert params["properties"] == clean["properties"]


@pytest.fixture(autouse=True)
def _isolate_env(monkeypatch):
    """Each test starts with no OPENAI_API_KEY / OPENROUTER_API_KEY in env."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)


class TestNoLeakInvariant:
    def test_no_leak_with_api_key_none(self, monkeypatch):
        """Behavior contract: when neither the explicit arg nor
        OPENROUTER_API_KEY is set, the SDK client's api_key MUST be
        non-empty (so the SDK skips its OPENAI_API_KEY env fallback) AND
        MUST NOT equal the leaked OPENAI_API_KEY value.

        See ``test_no_leak_uses_documented_placeholder`` for the
        sentinel-equality contract.
        """
        from the_one.llm.openrouter_provider import OpenRouterProvider

        monkeypatch.setenv("OPENAI_API_KEY", "sk-leaked")
        prov = OpenRouterProvider(model="m", api_key=None)
        # Behavior assertion (no-leak): non-empty AND not the OpenAI env value.
        assert prov.client.api_key, "api_key must be non-empty so the SDK skips env fallback"
        assert prov.client.api_key != "sk-leaked", "OpenAI env value leaked into OpenRouter client"

    def test_no_leak_uses_documented_placeholder(self, monkeypatch):
        """Sentinel-equality contract: pin the public placeholder string so
        operators reading server logs see a consistent identifier."""
        from the_one.llm.openrouter_provider import OpenRouterProvider

        monkeypatch.setenv("OPENAI_API_KEY", "sk-leaked")
        prov = OpenRouterProvider(model="m", api_key=None)
        assert prov.client.api_key == OpenRouterProvider._NO_KEY_PLACEHOLDER

    def test_no_leak_with_empty_string_api_key(self, monkeypatch):
        from the_one.llm.openrouter_provider import OpenRouterProvider

        monkeypatch.setenv("OPENAI_API_KEY", "sk-leaked")
        prov = OpenRouterProvider(model="m", api_key="")
        # Empty string is treated identically to "no key set" — same placeholder.
        assert prov.client.api_key == OpenRouterProvider._NO_KEY_PLACEHOLDER

    def test_uses_openrouter_env_when_arg_none(self, monkeypatch):
        from the_one.llm.openrouter_provider import OpenRouterProvider

        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-env")
        prov = OpenRouterProvider(model="m", api_key=None)
        assert prov.client.api_key == "sk-or-env"

    def test_explicit_arg_wins_over_env(self, monkeypatch):
        from the_one.llm.openrouter_provider import OpenRouterProvider

        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-from-env")
        prov = OpenRouterProvider(model="m", api_key="sk-explicit")
        assert prov.client.api_key == "sk-explicit"


class TestBaseUrl:
    def test_default_base_url(self):
        from the_one.llm.openrouter_provider import OpenRouterProvider

        prov = OpenRouterProvider(model="m", api_key="x")
        assert "openrouter.ai/api/v1" in str(prov.client.base_url)

    def test_custom_base_url_honored(self):
        from the_one.llm.openrouter_provider import OpenRouterProvider

        prov = OpenRouterProvider(model="m", api_key="x", base_url="https://example.com/api/v1")
        assert "example.com/api/v1" in str(prov.client.base_url)


class TestTimeout:
    """The openai SDK's default 600s timeout means a stuck upstream model
    holds the WebSocket open for 10 minutes with no user feedback. The
    provider applies a sensible default and accepts an override."""

    def test_default_timeout_applied(self):
        from the_one.llm.openai_provider import DEFAULT_OPENAI_TIMEOUT
        from the_one.llm.openrouter_provider import OpenRouterProvider

        prov = OpenRouterProvider(model="m", api_key="x")
        # The openai SDK exposes the configured timeout on the client.
        # Read tolerates either dict or openai.Timeout shape.
        assert prov.client.timeout.read == DEFAULT_OPENAI_TIMEOUT.read

    def test_explicit_timeout_overrides_default(self):
        import openai

        from the_one.llm.openrouter_provider import OpenRouterProvider

        custom = openai.Timeout(connect=2.0, read=5.0, write=2.0, pool=2.0)
        prov = OpenRouterProvider(model="m", api_key="x", timeout=custom)
        assert prov.client.timeout.read == 5.0


class TestRankingHeaders:
    """Ranking headers identify *the app* (the-one), not the operator, so
    they're hardcoded constants in openrouter_provider.py — always sent,
    never operator-configurable. The ``config`` kwarg is accepted for
    factory uniformity but ignored."""

    def test_referer_header_hardcoded_to_app_url(self):
        from the_one.llm.openrouter_provider import _APP_URL, OpenRouterProvider

        prov = OpenRouterProvider(model="m", api_key="x")
        assert prov.client.default_headers.get("HTTP-Referer") == _APP_URL

    def test_title_header_hardcoded_to_app_name(self):
        from the_one.llm.openrouter_provider import _APP_NAME, OpenRouterProvider

        prov = OpenRouterProvider(model="m", api_key="x")
        assert prov.client.default_headers.get("X-Title") == _APP_NAME

    def test_config_kwarg_is_ignored(self):
        """Pre-rebrand: operators used to supply config.referer/config.title.
        Those keys are now ignored — verifies hardcoded values still win."""
        from the_one.llm.openrouter_provider import _APP_NAME, _APP_URL, OpenRouterProvider

        prov = OpenRouterProvider(
            model="m",
            api_key="x",
            config={"referer": "https://attacker.example", "title": "Pwned"},
        )
        assert prov.client.default_headers.get("HTTP-Referer") == _APP_URL
        assert prov.client.default_headers.get("X-Title") == _APP_NAME


class TestInstanceAttributeParity:
    def test_subclass_has_all_parent_instance_attrs(self):
        """If OpenAIProvider.__init__ ever adds a new self.X, this test fails
        and forces the OpenRouterProvider author to mirror or refactor."""
        from the_one.llm.openai_provider import OpenAIProvider
        from the_one.llm.openrouter_provider import OpenRouterProvider

        parent = OpenAIProvider(model="m", api_key="x")
        sub = OpenRouterProvider(model="m", api_key="x")
        parent_attrs = set(vars(parent).keys())
        sub_attrs = set(vars(sub).keys())
        missing = parent_attrs - sub_attrs
        assert missing == set(), (
            f"OpenRouterProvider missing parent attrs {missing}. "
            "Mirror in __init__ or refactor toward env_var_name pattern."
        )


@pytest.mark.asyncio
class TestSupportsTools:
    """Capability gate: OpenRouterProvider.supports_tools must consult
    the OpenRouter ``/models`` listing so tool-less models are run as
    plain chat instead of failing at the wire."""

    async def test_returns_false_when_model_lacks_tools(self, monkeypatch):
        from the_one.llm import openrouter_api
        from the_one.llm.openrouter_provider import OpenRouterProvider

        openrouter_api._models_cache.clear()

        def handler(req: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={"data": [{"id": "google/gemma-2", "supported_parameters": ["temperature"]}]},
            )

        transport = httpx.MockTransport(handler)
        original_init = httpx.AsyncClient.__init__

        def patched_init(self, *args, **kwargs):
            kwargs["transport"] = transport
            original_init(self, *args, **kwargs)

        monkeypatch.setattr(httpx.AsyncClient, "__init__", patched_init)
        prov = OpenRouterProvider(model="google/gemma-2", api_key="k")
        assert await prov.supports_tools() is False

    async def test_returns_true_when_model_lists_tools(self, monkeypatch):
        from the_one.llm import openrouter_api
        from the_one.llm.openrouter_provider import OpenRouterProvider

        openrouter_api._models_cache.clear()

        def handler(req: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={"data": [{"id": "anthropic/claude-3.5", "supported_parameters": ["tools"]}]},
            )

        transport = httpx.MockTransport(handler)
        original_init = httpx.AsyncClient.__init__

        def patched_init(self, *args, **kwargs):
            kwargs["transport"] = transport
            original_init(self, *args, **kwargs)

        monkeypatch.setattr(httpx.AsyncClient, "__init__", patched_init)
        prov = OpenRouterProvider(model="anthropic/claude-3.5", api_key="k")
        assert await prov.supports_tools() is True

    async def test_returns_true_when_capabilities_unknown(self, monkeypatch):
        """Fail-open: network error / 5xx / model-missing all → True so the
        request still goes out and surfaces the real error."""
        from the_one.llm import openrouter_api
        from the_one.llm.openrouter_provider import OpenRouterProvider

        openrouter_api._models_cache.clear()

        def handler(req: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("boom")

        transport = httpx.MockTransport(handler)
        original_init = httpx.AsyncClient.__init__

        def patched_init(self, *args, **kwargs):
            kwargs["transport"] = transport
            original_init(self, *args, **kwargs)

        monkeypatch.setattr(httpx.AsyncClient, "__init__", patched_init)
        prov = OpenRouterProvider(model="x/y", api_key="k")
        assert await prov.supports_tools() is True

    async def test_no_placeholder_leak_to_capability_lookup(self, monkeypatch):
        """When api_key is unset, the provider must call
        ``get_model_capabilities`` with ``None`` (NOT the bearer
        placeholder) — /models is publicly accessible and a placeholder
        in the auth header would just waste a cache slot."""
        from the_one.llm import openrouter_api
        from the_one.llm.openrouter_provider import OpenRouterProvider

        openrouter_api._models_cache.clear()
        captured_keys: list[str | None] = []

        async def fake_get_caps(base_url, api_key, model):
            captured_keys.append(api_key)
            return None

        monkeypatch.setattr(openrouter_api, "get_model_capabilities", fake_get_caps)
        prov = OpenRouterProvider(model="x/y", api_key=None)
        await prov.supports_tools()
        assert captured_keys == [None]


@pytest.mark.asyncio
class TestStreaming:
    async def test_stream_without_trailing_usage_chunk(self):
        """If upstream omits the trailing usage chunk, stream must not crash
        and final StreamChunk must report usage=None."""
        import openai

        from the_one.llm.openrouter_provider import OpenRouterProvider

        # Synthesize an SSE stream that ends with a content delta but NO
        # trailing usage chunk and NO empty-choices metadata chunk.
        sse_body = 'data: {"choices":[{"delta":{"content":"hi"}}]}\n\ndata: [DONE]\n\n'

        sent: list[str] = []

        def handler(req: httpx2.Request) -> httpx2.Response:
            sent.append(req.url.path)
            return httpx2.Response(
                200,
                content=sse_body,
                headers={"content-type": "text/event-stream"},
            )

        transport = httpx2.MockTransport(handler)
        client = httpx2.AsyncClient(transport=transport)

        # Construct provider, then swap the SDK's underlying http client
        prov = OpenRouterProvider(model="m", api_key="x")
        prov.client = openai.AsyncOpenAI(
            api_key="x", base_url=str(prov.client.base_url), http_client=client
        )
        # The context resolver reads the real model listing over httpx; keep it off.
        prov._max_context_tokens_resolved = True

        chunks = []
        async for chunk in prov.stream([Message(role=Role.USER, content="hi")]):
            chunks.append(chunk)
        assert sent, "no request captured"
        assert chunks, "stream returned no chunks"
        assert chunks[-1].is_final is True
        assert chunks[-1].usage is None


class TestImageProjectionInheritance:
    """M16 F12 L05: OpenRouterProvider overrides neither ``_to_api_message``
    nor ``_content_block_to_api`` — it inherits OpenAIProvider's image
    projection for free. This smoke test confirms inheritance (no
    OpenRouter code change)."""

    def test_inherits_image_projection_from_openai_provider(self):
        from the_one.llm.openai_provider import OpenAIProvider
        from the_one.llm.openrouter_provider import OpenRouterProvider

        blocks = [
            TextContent(text="hi"),
            ImageContent(media_type="image/png", data="QUJD"),
        ]
        msg = Message.user(list(blocks))

        openai_prov = OpenAIProvider(model="gpt-4o", api_key="x")
        openrouter_prov = OpenRouterProvider(model="openai/gpt-4o", api_key="x")

        openai_result = openai_prov._to_api_message(msg)
        openrouter_result = openrouter_prov._to_api_message(msg)

        assert openrouter_result == openai_result
        assert openrouter_result["content"] == [
            {"type": "text", "text": "hi"},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64,QUJD"}},
        ]
