"""Per-provider-type model listing.

Moved out of ``GET /api/providers/{provider_id}/models`` (M41 F1 L1) so a tool can
list a provider's models without importing the route table. The route looks the
provider up, calls ``list_models_for_provider`` and turns a ``ModelListingError``
into an ``HTTPException``.

The test seams of the old route body are kept: ``httpx``, ``ollama_api``,
``openrouter_api`` and ``plan_credentials`` are called through their module
objects, and ``openai`` / ``anthropic`` are imported inside their branches.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from the_one.db.models import LLMProviderConfig
from the_one.llm import ollama_api, plan_credentials
from the_one.llm.provider_service import PLAN_TOKEN_TYPE as _PLAN_TOKEN_TYPE

logger = logging.getLogger(__name__)


class ModelListingError(Exception):
    """A listing failure, carrying the HTTP ``status`` and ``detail`` the route raises."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _plan_bearer_client(anthropic_mod: Any, token: str) -> Any:
    """Build a bearer-mode Anthropic SDK client for plan-token calls.

    Mirrors ``AnthropicPlanProvider._build_client``: ``auth_token`` bearer
    mode + the OAuth beta header, with ``api_key`` force-nulled so the
    SDK's ``ANTHROPIC_API_KEY`` env fallback can't flip it into
    ``x-api-key`` mode. Takes the (handler-locally imported) ``anthropic``
    module as a parameter so tests can substitute it via ``sys.modules``.
    """
    from the_one.llm.anthropic_plan_provider import OAUTH_BETA_HEADER

    client = anthropic_mod.AsyncAnthropic(
        api_key=None,
        auth_token=token,
        default_headers={"anthropic-beta": OAUTH_BETA_HEADER},
    )
    client.api_key = None
    return client


def _auth_headers(api_key: str | None) -> dict[str, str]:
    if api_key:
        return {"Authorization": f"Bearer {api_key}"}
    return {}


async def list_models_for_provider(provider: LLMProviderConfig) -> list[dict[str, Any]]:
    """List the models of a stored provider; ``[]`` for a type with no live listing."""
    if provider.type == "mock":
        models = provider.config.get("models", ["mock-default"])
        return [{"id": m, "name": m} for m in models]
    elif provider.type == "ollama":
        try:
            base = ollama_api.strip_v1(provider.base_url)
            models = await ollama_api.list_models(base)
            # Capabilities + context_length come from /api/show — cached per
            # (base, model) for the capabilities frozenset (TTL-based). Gather
            # both in parallel; on failure, return null so the UI renders the
            # row without chips rather than failing the whole list.
            # F6.5 L04: context_length surfaced for the Studio agent-editor
            # per-model "max" chip — operator-visible verification that the
            # L01 lazy resolver will see the right denominator.
            cap_tasks = [ollama_api.get_model_capabilities(base, m.get("name", "")) for m in models]
            ctx_tasks = [
                ollama_api.get_model_context_length(base, m.get("name", "")) for m in models
            ]
            caps_list, ctx_list = await asyncio.gather(
                asyncio.gather(*cap_tasks, return_exceptions=True),
                asyncio.gather(*ctx_tasks, return_exceptions=True),
            )
            enriched = []
            for m, caps, ctx in zip(models, caps_list, ctx_list, strict=False):
                cap_array = sorted(caps) if isinstance(caps, frozenset | set) else None
                ctx_value = ctx if isinstance(ctx, int) else None
                enriched.append(
                    {
                        "id": m.get("name", ""),
                        "name": m.get("name", ""),
                        "size": m.get("size"),
                        "capabilities": cap_array,
                        "context_length": ctx_value,
                    }
                )
            return enriched
        except Exception as e:
            raise ModelListingError(502, str(e))
    elif provider.type == "openrouter":
        from the_one.llm import openrouter_api

        try:
            raw = await openrouter_api.list_models(provider.base_url, provider.api_key)
        except httpx.TimeoutException:
            raise ModelListingError(504, "OpenRouter timed out")
        except httpx.HTTPStatusError as e:
            # Mirror upstream status code + body excerpt; collapse 5xx → 502.
            upstream = e.response.status_code
            mapped = 502 if upstream >= 500 else upstream
            body_text = (e.response.text or "")[:200].strip()
            raise ModelListingError(
                mapped,
                f"OpenRouter HTTP {upstream}: {body_text}",
            )
        except httpx.RequestError as e:
            raise ModelListingError(502, f"OpenRouter unreachable: {e}")
        except ValueError as e:
            # Shape contract violation — NOT unreachability. Distinct
            # status so operators don't chase a network problem that
            # isn't there.
            raise ModelListingError(
                500,
                f"OpenRouter API contract violation: {e}",
            )
        return [
            {
                "id": m.id,
                "name": m.name if m.name else m.id,
                "supported_parameters": m.supported_parameters or [],
                "context_length": m.context_length,
                "description": m.description,
                # alias for the Studio capability chip — frontend reads `capabilities`
                "capabilities": m.supported_parameters or [],
            }
            for m in raw
        ]
    elif provider.type == "openai-compatible":
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(
                    f"{provider.base_url.rstrip('/')}/models",
                    headers=_auth_headers(provider.api_key),
                )
                resp.raise_for_status()
            data = resp.json().get("data", [])
            return [{"id": m.get("id", ""), "name": m.get("id", "")} for m in data]
        except Exception as e:
            raise ModelListingError(502, str(e))
    elif provider.type == "openai":
        try:
            import openai

            from the_one.llm.model_catalog import context_window_for

            client = openai.AsyncOpenAI(api_key=provider.api_key)
            response = await client.models.list()
            return [
                {"id": m.id, "name": m.id, "context_length": context_window_for("openai", m.id)}
                for m in response.data
            ]
        except Exception as e:
            raise ModelListingError(502, str(e))
    elif provider.type == "anthropic":
        try:
            import anthropic

            from the_one.llm.model_catalog import context_window_for

            client = anthropic.AsyncAnthropic(api_key=provider.api_key)
            response = await client.models.list()
            # context_length is catalog-sourced per model: 1M for current Claude
            # (claude-sonnet-4 family), 200k for Haiku-class, null if unknown.
            return [
                {
                    "id": m.id,
                    "name": getattr(m, "display_name", m.id),
                    "context_length": context_window_for("anthropic", m.id),
                }
                for m in response.data
            ]
        except Exception as e:
            raise ModelListingError(502, str(e))
    elif provider.type == "anthropic-plan":
        import anthropic

        from the_one.llm.model_catalog import context_window_for, models_for

        # DD-5: live listing with a token from the credential-source
        # accessor; on ANY failure (re-auth required, network, upstream
        # rejection of plan tokens) fall back to the static Anthropic
        # catalog entries so the Studio model picker always has options.
        # Context windows resolve via provider name "anthropic" — the
        # catalog's _TARGET_PROVIDERS doesn't know the plan type string.
        try:
            token = await plan_credentials.get_credential_source(provider.id).get_access_token()
            client = _plan_bearer_client(anthropic, token)
            response = await client.models.list()
            return [
                {
                    "id": m.id,
                    "name": getattr(m, "display_name", m.id),
                    "context_length": context_window_for("anthropic", m.id),
                }
                for m in response.data
            ]
        except Exception:
            logger.warning(
                "anthropic-plan: live model listing failed for provider %r; "
                "serving static catalog fallback",
                provider.id,
                exc_info=True,
            )
            return [
                {"id": model_id, "name": model_id, "context_length": window}
                for model_id, window in sorted(models_for("anthropic").items())
            ]

    elif provider.type == _PLAN_TOKEN_TYPE:
        from the_one.llm.model_catalog import context_window_for, models_for

        static_catalog = [
            {"id": model_id, "name": model_id, "context_length": window}
            for model_id, window in sorted(models_for("anthropic").items())
        ]
        # No token: serve the static catalog without building a client (the
        # SDK would read ``ANTHROPIC_AUTH_TOKEN`` from the environment).
        if not provider.api_key:
            return static_catalog
        try:
            import anthropic

            client = _plan_bearer_client(anthropic, provider.api_key)
            response = await client.models.list()
            return [
                {
                    "id": m.id,
                    "name": getattr(m, "display_name", m.id),
                    "context_length": context_window_for("anthropic", m.id),
                }
                for m in response.data
            ]
        except Exception:
            logger.warning(
                "anthropic-plan-token: live model listing failed for provider %r; "
                "serving static catalog fallback",
                provider.id,
                exc_info=True,
            )
            return static_catalog

    return []
