"""Anthropic plan provider — bearer-token subclass of AnthropicProvider.

M19 F01 DD-4 (skeleton half): ``AnthropicPlanProvider`` overrides ONLY the
SDK-client construction seam (``_build_client``) to authenticate with a
consumer-OAuth access token (``auth_token`` bearer mode + the
``anthropic-beta: oauth-2025-04-20`` header) instead of an API key.
Everything else — ``_build_kwargs``, streaming, thinking capture/replay,
tool schema sanitization, the strip-and-retry loop — is inherited. Mirrors the
``OpenRouterProvider(OpenAIProvider)`` precedent.

M19 F01 L02 (DD-3 half): tokens are fed by the self-resolving credential
source keyed by ``provider_config_id``. The ``_before_request`` hook
(awaited by the parent at the top of ``complete()``/``stream()``) obtains
a fresh access token from ``plan_credentials.get_credential_source`` and
applies it via **in-place ``client.auth_token`` mutation** — design-review
verified against anthropic SDK 2.23.0 (the bearer header is built per
request; nothing is cached at construction) and
premise-pinned by ``tests/test_anthropic_provider.py``.

Precedence: an explicit ``access_token`` constructor kwarg (tests,
conformance suites, back-door feeds) WINS over source resolution — the
hook short-circuits and the registry is never consulted. A provider with
neither a static token nor stored credentials raises the typed
:class:`~the_one.llm.plan_credentials.ReauthRequiredError` at
``_before_request`` time (actionable, not a bare SDK auth error).
"""

from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator
from typing import Any

import anthropic

from the_one.llm import output_limits
from the_one.llm._sdk_clients import NO_CREDENTIAL_PLACEHOLDER, build_client
from the_one.llm.anthropic_provider import AnthropicProvider
from the_one.llm.base import Message, StreamChunk
from the_one.llm.registry import register_provider

# Beta flag Anthropic requires for consumer-OAuth (plan) bearer tokens.
OAUTH_BETA_HEADER = "oauth-2025-04-20"


class PlanTokenMissingError(Exception):
    """A token-type plan provider has no stored token."""


class PlanTokenRejectedError(Exception):
    """Anthropic answered 401 to a stored plan token."""


class PlanRequestRefusedError(Exception):
    """A plan refused a request with the bare ``429 "Error"`` block."""


PLAN_TOKEN_REJECTED_MESSAGE = (
    "The Claude Plan token was rejected; it may have expired or been revoked. "
    "Run claude setup-token and paste the new token in Library > Model providers."
)
PLAN_TOKEN_MISSING_MESSAGE = (
    "This Claude Plan (Token) provider has no token. Paste a token from "
    "claude setup-token in Library > Model providers."
)


class AnthropicPlanProvider(AnthropicProvider):
    name = "anthropic-plan"

    def __init__(
        self,
        model: str = "claude-sonnet-4-6",
        api_key: str | None = None,
        *,
        access_token: str | None = None,
        provider_config_id: str | None = None,
        **kwargs: Any,
    ):
        # Stashed BEFORE super().__init__ because the parent constructor
        # calls _build_client(), which reads _access_token.
        self._access_token = access_token
        # Leg 2's credential source resolves by this id; stored now so the
        # constructor surface is final for all construction sites.
        self.provider_config_id = provider_config_id
        super().__init__(model=model, api_key=api_key, **kwargs)

    def _build_client(self, api_key: str | None) -> anthropic.AsyncAnthropic:
        """Bearer-token client: ``auth_token`` + OAuth beta header.

        A token is always passed (a placeholder until ``_before_request``
        sets or refuses one), so the SDK never reads the environment or a
        sign-in profile for a credential. ``api_key`` is also forced to
        ``None``: plan providers authenticate with the OAuth bearer token
        only, and the stored-config ``api_key`` arg is deliberately ignored.
        """
        client = build_client(
            anthropic.AsyncAnthropic,
            api_key=None,
            auth_token=self._access_token or NO_CREDENTIAL_PLACEHOLDER,
            default_headers={"anthropic-beta": OAUTH_BETA_HEADER},
        )
        client.api_key = None
        return client

    def _betas(self, features: list[str]) -> list[str]:
        # Sortie 38: the request's header replaces the client's, which names this one.
        return [OAUTH_BETA_HEADER, *features]

    async def _before_request(self) -> None:
        """Ensure a fresh OAuth access token before every request (DD-3/DD-4).

        - Explicit ``access_token`` kwarg wins: static-token providers
          (tests, conformance) never consult the credential-source
          registry — short-circuit.
        - Otherwise resolve the process-wide credential source by
          ``provider_config_id`` and apply its token by mutating
          ``client.auth_token`` in place (the SDK reads the bearer
          header per-request; see module docstring). The source refreshes
          proactively / single-flight and raises the typed
          ``ReauthRequiredError`` on terminal failure — which propagates
          from here so agents fail actionably instead of with a bare SDK
          auth error.
        """
        if self._access_token:
            return
        # Lazy import: keeps the module importable without touching the
        # credential-source machinery for static-token construction, and
        # mirrors the registry's lazy-load style.
        from the_one.llm.plan_credentials import ReauthRequiredError, get_credential_source

        if self.provider_config_id is None:
            raise ReauthRequiredError(
                "<unsaved>",
                (
                    "Anthropic plan provider was constructed without an access "
                    "token or a provider config id — sign in to the provider "
                    "in Library › Model providers and rebuild the agent."
                ),
            )
        source = get_credential_source(self.provider_config_id)
        self.client.auth_token = await source.get_access_token()

    def _output_cache_key(self) -> tuple:
        """Output-limit cache key (sortie 30 DD7): the OAuth token rotates, so a plan provider
        keys on its config id (the token's fingerprint only when it has none)."""
        who = self.provider_config_id or output_limits.fingerprint(
            self._access_token or getattr(self.client, "auth_token", None)
        )
        return (self.name, who, self.model)

    def _translate_plan_error(self, exc: anthropic.AnthropicError) -> Exception | None:
        """Map a plan-specific SDK error to a clearer one, or ``None``.

        Plans answer ``429 {"error": {"message": "Error"}}`` for models they
        will not run for third-party apps. That bare text reads as a rate
        limit; translate it. Matches on ``exc.body`` (never ``str(exc)``,
        which is ``"Error code: 429 - {...}"``); any other 429 passes through.
        """
        if isinstance(exc, anthropic.RateLimitError):
            body = exc.body
            err = body.get("error") if isinstance(body, dict) else None
            if isinstance(err, dict) and err.get("message") == "Error":
                return PlanRequestRefusedError(
                    f"Your Claude plan didn't allow this request to {self.model}. "
                    "It may be a usage limit, or this model may not be available to "
                    "plan tokens in third-party apps. Try another model; older Haiku "
                    "models are the most likely to work."
                )
        return None

    async def complete(
        self,
        messages: list[Message],
        tools: list[dict[str, Any]] | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        *,
        enable_thinking: bool | None = None,
    ) -> Message:
        try:
            return await super().complete(
                messages, tools, temperature, max_tokens, enable_thinking=enable_thinking
            )
        except anthropic.AnthropicError as exc:
            translated = self._translate_plan_error(exc)
            if translated is None:
                raise
            raise translated from exc

    async def stream(
        self,
        messages: list[Message],
        tools: list[dict[str, Any]] | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        *,
        enable_thinking: bool | None = None,
    ) -> AsyncIterator[StreamChunk]:
        yielded = False
        try:
            async with contextlib.aclosing(
                super().stream(
                    messages, tools, temperature, max_tokens, enable_thinking=enable_thinking
                )
            ) as it:
                async for chunk in it:
                    yielded = True
                    yield chunk
        except anthropic.AnthropicError as exc:
            if yielded:
                raise
            translated = self._translate_plan_error(exc)
            if translated is None:
                raise
            raise translated from exc


class AnthropicPlanTokenProvider(AnthropicPlanProvider):
    """Plan provider fed by a pasted ``claude setup-token`` token.

    Constructed with ``access_token=<stored api_key>``; never consults the
    credential-source registry. Rejected tokens (401) get an actionable error.
    """

    name = "anthropic-plan-token"

    async def _before_request(self) -> None:
        if not self._access_token:
            raise PlanTokenMissingError(PLAN_TOKEN_MISSING_MESSAGE)

    def _translate_plan_error(self, exc: anthropic.AnthropicError) -> Exception | None:
        if isinstance(exc, anthropic.AuthenticationError):
            return PlanTokenRejectedError(PLAN_TOKEN_REJECTED_MESSAGE)
        return super()._translate_plan_error(exc)


register_provider("anthropic-plan", AnthropicPlanProvider)
register_provider("anthropic-plan-token", AnthropicPlanTokenProvider)
