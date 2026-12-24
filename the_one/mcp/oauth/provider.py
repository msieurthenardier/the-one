"""The project's ``OAuthClientProvider``: stored tokens carry their expiry (squawk 0444).

The SDK's ``OAuthClientProvider._initialize`` loads the stored tokens but never calls
``context.update_token_expiry``, so ``token_expiry_time`` stays ``None`` and
``is_token_valid()`` reads an expired stored token as valid.

Why this still exists under mcp 2.4 (sortie 36): 2.4 also renews after a 401, so an
expired sign-in would recover without it, but only after the expired token was sent. With
the expiry known, no expired token leaves the app. The renewal itself follows discovery:
2.4 sends a refresh token only to the issuer it is bound to (``bound_issuer``,
``bound_client_id``; see ``storage``).

Every connection builds a fresh provider, so every connection starts in that state.
``MCPSourceTokenStorage.get_tokens`` returns a relative ``expires_in`` computed at read
time (clamped at 0), so seeding the expiry right after the load is enough. A token
with ``expires_in=None`` (no expiry stored) keeps the old behaviour: treated as valid.

The provider also tells a sign-in server that is down from one that said no. The SDK
treats every failed renewal the same way (it goes on to a new sign-in), so a short outage
would sign the user out. ``renewal_interrupted`` says that the last renewal met a passing
failure; ``MCPClient`` reads it and raises a connection error in place of
``MCPAuthRequired``.

This is the one place the code base constructs the SDK provider; import
``TheOneOAuthClientProvider`` from here (``provider_factory`` re-exports nothing else).
"""

from __future__ import annotations

import time
from collections.abc import AsyncGenerator

import httpx2
from mcp.client.auth import OAuthClientProvider


def _is_renewal(request: httpx2.Request) -> bool:
    return request.method == "POST" and b"grant_type=refresh_token" in request.content


class TheOneOAuthClientProvider(OAuthClientProvider):
    """``OAuthClientProvider`` that seeds the token expiry when it loads stored tokens, and
    remembers whether a renewal failed for a passing reason."""

    #: A stored sign-in could not be renewed because of no answer, a 429 or a 5xx.
    renewal_interrupted: bool = False

    async def _auth_flow(
        self, request: httpx2.Request
    ) -> AsyncGenerator[httpx2.Request, httpx2.Response]:
        """The SDK's flow, watched. Only a stored sign-in with a refresh token can be
        renewed at all; without one nothing is worth keeping, and the user is asked to
        sign in. Two steps of a renewal can be interrupted:

        - Discovery (every GET), but only while no address answered with a document. One
          address that always fails beside one that works stops nothing.
        - The renewal request itself. Its own answer decides, with one exception: after a
          discovery that found nothing the SDK guesses the token endpoint, and a 404 from
          a guess refuses nothing.

        Any other request (registration, the code exchange) belongs to a new sign-in.
        """
        flow = super()._auth_flow(request)
        renewal = discovery = False
        try:
            outgoing = await flow.__anext__()  # loads the stored sign-in
            tokens = self.context.current_tokens
            renewable = tokens is not None and bool(tokens.refresh_token)
            while True:
                finding = outgoing is not request and outgoing.method == "GET"
                renewing = outgoing is not request and _is_renewal(outgoing)
                if finding or renewing:
                    # Stands if no answer comes: the driver then closes this generator.
                    self.renewal_interrupted = renewable
                response = yield outgoing
                if finding or renewing:
                    status = response.status_code
                    passing = status == 429 or status >= 500
                    if renewing:
                        renewal = passing
                        if status in (200, 400, 401):
                            discovery = False
                    elif passing or status == 200:
                        discovery = passing
                    self.renewal_interrupted = renewable and (renewal or discovery)
                outgoing = await flow.asend(response)
        except StopAsyncIteration:
            return
        finally:
            await flow.aclose()

    async def _initialize(self) -> None:
        await super()._initialize()
        tokens = self.context.current_tokens
        if tokens is None:
            return
        if tokens.expires_in is not None and tokens.expires_in <= 0:
            # Already expired. ``update_token_expiry`` would give ``time.time() + 0``, and
            # ``is_token_valid`` is ``time.time() <= expiry``, so a coarse clock (Windows)
            # could still read it as valid. Pin the expiry strictly in the past. Not 0:
            # a falsy expiry reads as valid.
            self.context.token_expiry_time = time.time() - 1.0
            return
        self.context.update_token_expiry(tokens)
