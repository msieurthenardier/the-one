"""The MCP connection check's two large functions, split out of ``api.py`` (Mission 37 F2 L1).

A plain module, not a router: ``mcp_connection_api.py`` holds the routes and the builders and
imports this module; this module reaches the builders through ``mcp_connection_api`` at call
time (so a patch on a builder there applies here too, and there is no import cycle at load).
``api.py`` helpers are reached through ``_api`` at call time, as in ``routines_api.py``, so a
``patch("the_one.interfaces.web.api.httpx2")`` still applies.
"""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Any, Literal
from urllib.parse import parse_qs, urlsplit

from the_one.db.models import MCPSource
from the_one.interfaces.web.mcp_connection_check import (
    ConnectionCheck,
    SignInReplacedError,
    SupersededError,
    list_and_store,
)
from the_one.mcp._era import forget_era
from the_one.mcp._overrides import configured_names, missing_values
from the_one.mcp.oauth import _state as oauth_state
from the_one.mcp.oauth.storage import without_sign_in

if TYPE_CHECKING:
    from the_one.db.repositories import MCPSourceRepository

logger = logging.getLogger(__name__)


class _ApiModule:
    """Call-time lookup of ``api.py`` names (no import at load: ``api`` imports this module)."""

    def __getattr__(self, name: str) -> Any:
        from the_one.interfaces.web import api

        return getattr(api, name)


_api = _ApiModule()


async def _connect_with_tokens(
    source: MCPSource,
    source_id: str,
    repo: MCPSourceRepository,
    *,
    cache_write: Literal["none", "shared", "shared_no_posture"] = "shared",
    check: ConnectionCheck | None = None,
) -> dict[str, Any]:
    """Run:func:`_connect_with_tokens_inner` on its OWN task (sortie 22).

    A refused sign-in (``interactive=False``) fails the SDK's transport task group at
    once; ``MCPClient`` then abandons the transport stack, which leaves the cancelled
    anyio scope entered on the task that ran ``connect``. That task would receive a
    ``CancelledError`` at its next ``await``. The pool avoids it by connecting on a
    worker task that simply ends; this does the same, so the route's own task (which
    goes on to clear tokens and run Phase B) is never left inside a cancelled scope.
    Awaiting the task directly keeps cancellation flowing outer -> inner.
    """
    return await asyncio.ensure_future(
        _connect_with_tokens_inner(source, source_id, repo, cache_write=cache_write, check=check)
    )


async def _connect_with_tokens_inner(
    source: MCPSource,
    source_id: str,
    repo: MCPSourceRepository,
    *,
    cache_write: Literal["none", "shared", "shared_no_posture"] = "shared",
    check: ConnectionCheck | None = None,
) -> dict[str, Any]:
    """Phase A of the Library Test, shared with the per-agent test route (sortie 09 DD6).

    Tokens present: build the OAuth provider WITHOUT a consent future (this path
    never kicks a flow) and connect + list_tools with it. MUST thread the provider
    through ``MCPClient`` or the SDK has no way to apply the cached tokens (a bare
    client sends Bearer-less requests and always 401s).

    ``cache_write``: ``"shared"`` and ``"shared_no_posture"`` both write today's
    fields into ``source.config._cache`` (this block never wrote ``auth_posture``);
    ``"none"`` writes nothing. The write is best-effort and happens INSIDE the
    ``async with`` after ``list_tools()`` succeeds, so a failed listing does not
    pollute the cache.

    Returns ``{status: "ok", tools, capabilities}``. Errors are RE-RAISED untouched
    (``MCPAuthRequired``, ``MCPConnectionError``, ``MCPVersionMismatch``) so the
    caller decides: the Library Test clears a refused sign-in and falls through to
    Phase B; the per-agent route reports them and never touches tokens. The
    imports stay function-local because tests patch ``the_one.mcp.client.MCPClient``.

    ``check`` (sortie 36; the Library Test only) guards the write and learns the token
    storage, so a refused sign-in is cleared only while it is still the stored one.
    """
    from the_one.mcp.client import MCPClient
    from the_one.mcp.oauth import build_oauth_provider_for_source

    provider_a = build_oauth_provider_for_source(
        source,
        repo,
        f"test:{source_id}",
        source_id=source_id,
        tool_call_id=None,
        resource_metadata_url=None,
        consent_url_future=None,  # Phase A doesn't kick a flow
        interactive=False,  # a dead refresh token falls through to Phase B at once
        **({"sign_in_number": check.sign_in_number} if check is not None else {}),
    )
    if check is not None:
        check.storage = getattr(getattr(provider_a, "context", None), "storage", None)
    async with MCPClient(
        source=source,
        auth_provider=provider_a,
        fresh_negotiation=True,
        record_era=False,
    ) as client:
        return await list_and_store(
            client, source_id, repo, check=check, write=cache_write != "none"
        )


async def _test_mcp_connection_inner(check: ConnectionCheck) -> dict[str, Any]:
    """Connect + list_tools probe; kicks OAuth flow if needed via popup-callback dance.

    Every check starts fresh (sortie 36, DD4): it closes the server's open connections and
    forgets the remembered protocol first, and a stored ``auth_posture`` is evidence, not a
    shortcut. A stored answer is replaced by a new one, never dropped beforehand. The
    sign-in is cleared only when the server refuses it; a server that does not answer keeps
    it. Raises ``SupersededError`` when the row moved on (``ConnectionCheck``).

    Behavior:
      - {status: "ok", tools: [...]} if connect + list_tools succeed
      - {status: "auth_required", consent_url, sign_in_id} if creds absent or
        MCPAuthRequired raised; SDK's auth flow runs as a background
        task waiting for /oauth/callback to deliver the code. The id names
        this sign-in in the server record's ``cancelled_sign_in_id``
      - {status: "error", error} for other failures (transport, version
        mismatch, non-streamable-http source, consent_url_timeout)

    Two-call dance: UI POSTs once; on auth_required opens a popup, waits
    for popup close, re-POSTs. The second POST hits the {status: "ok"}
    path because tokens have landed via the SDK's callback_handler.

    Only the saved server is checked: the route takes no body.

    F6.5 L3 — see flight artifact Design Decision §2 for the protocol.
    """
    from the_one.interfaces.web import mcp_connection_api as _conn
    from the_one.interfaces.web.app import _inflight_resume_tasks
    from the_one.mcp._pool import _evict_all_for_source
    from the_one.mcp.errors import MCPAuthRequired, MCPCredentialsRejected
    from the_one.mcp.oauth import build_oauth_provider_for_source

    repo, source_id = check.repo, check.source_id
    source = check.source
    await _evict_all_for_source(source_id)
    forget_era(source_id)

    # F9 L2 D1: dispatch stdio sources to their dedicated transient-client
    # path. Stdio has no OAuth concept (no Phase 0 / Phase A / Phase B), so
    # the workflow is a straight connect → list_tools → cache → return.
    # Other unsupported transports continue to surface a clear error.
    if source.type == "stdio":
        return await _conn._build_and_test_stdio_mcp(source, source_id, repo, check=check)
    if source.type != "streamable-http":
        return {
            "status": "error",
            "error": f"Test only supports streamable-http and stdio; got {source.type!r}",
        }

    # Phase 0: HTTP-level auth-posture probe (Shape C — A6 resolution).
    # Before engaging the SDK, ask the server itself: "do you require auth?"
    # The result is persisted at source.config._cache.auth_posture for the
    # pool worker; the next check asks again (sortie 36).
    #
    # Skip the probe when live tokens are present — Phase A is the right
    # path for token-bearing OAuth sources (no extra round trip).
    from the_one.mcp.transports.streamable_http import (
        _probe_auth_posture,
        build_request_headers,
    )

    signin_via_discover = False
    # True when Phase B was entered from THIS request's operator-header requests
    # getting 401 (probe verdict "oauth", or DD9's fall-through): the rejection
    # evidence for DD4 path (c). Phase A's stale-token fall-through leaves it False.
    rejection_evidence = False
    cached_posture = (source.config.get("_cache") or {}).get("auth_posture")
    has_live_tokens = bool(
        source.secrets.get("dcr_credentials") and source.secrets.get("access_token")
    )

    # Sortie 09 DD3: a source with a configured-but-blank header ("Set per agent")
    # takes this path BEFORE the cached-posture return and Phase 0's probe. With
    # live sign-in tokens, Phase A runs as today. Without them: the no-auth helper
    # runs without writing `auth_posture`, and only a 401 that names a sign-in
    # (`MCPAuthRequired`) goes on to Phase B -- a bare 401 is a plain
    # "needs a value" error, and no client registration runs.
    missing_entered = False
    if not has_live_tokens and missing_values(source, source):
        missing_result = await _conn._build_and_test_no_auth_mcp(
            source,
            source_id,
            repo,
            from_fallthrough=True,
            cache_write="shared_no_posture",
            classify=True,
            check=check,
        )
        if missing_result is not _conn._SIGNIN_REQUIRED:
            return missing_result
        missing_entered = True
        # No `_persist_oauth_posture` here and `rejection_evidence` stays False:
        # the 401 was to a request that lacked the blank header.
        signin_via_discover = True

    # Probe on every check without a live sign-in, whatever the stored posture says: the
    # user may have added a header since "oauth" was stored, and a server that was open may
    # want a sign-in now. A stored "no_auth" is still evidence (sortie 36, DD4): the server
    # once took a request without a sign-in, so its bare 401 to configured headers means a
    # rejected key, and no client registration or sign-in starts.
    known_open = cached_posture == "no_auth"
    if not has_live_tokens and not missing_entered:
        server_url = source.config.get("url", "")
        # Pass the operator's configured headers (static bearer, custom
        # key/value rows) so a header-auth server probes as no_auth instead
        # of being misclassified as oauth and kicking a doomed DCR flow.
        posture = await _probe_auth_posture(
            server_url, request_headers=build_request_headers(source)
        )
        if posture == "no_auth" or (posture == "error" and known_open):
            # (On a probe error the connect itself names the reason more clearly.)
            return await _conn._build_and_test_no_auth_mcp(source, source_id, repo, check=check)
        if posture == "error":
            return {"status": "error", "error": "connection probe failed"}
        if posture == "unexpected_status" or known_open:
            # DD9: the server answered the probe's bare `initialize` with a
            # status that is neither 200 nor 401 (e.g. 400 from a server that
            # speaks only 2026-07-28). Let the negotiating SDK path decide.
            # Also for a 401 from a server known to be open: see `known_open`.
            result = await _conn._build_and_test_no_auth_mcp(
                source,
                source_id,
                repo,
                from_fallthrough=True,
                classify=known_open,
                check=check,
            )
            if result is not _conn._SIGNIN_REQUIRED:
                return result
            # The SDK path hit a 401: sign in. A server that already rejects
            # `initialize` is asked with `server/discover` (DD10 amendment).
            signin_via_discover = posture == "unexpected_status"
        # Persist the hint BEFORE Phase B fires so a Phase B failure still leaves
        # a definitive signal for the pool worker (rather than inferring
        # auth-required from dcr_credentials presence).
        await _conn._persist_oauth_posture(check)
        rejection_evidence = True

    # Phase A: tokens present → build provider WITH consent_url_future=None
    # (test path doesn't kick the OAuth flow yet) and try connect + list_tools.
    # MUST thread auth_provider through MCPClient or the SDK has no way to
    # apply the cached tokens — bare MCPClient sends Bearer-less requests
    # and always 401s, defeating the "tokens present" fast path.
    if source.secrets.get("dcr_credentials") and source.secrets.get("access_token"):
        try:
            return await _connect_with_tokens(
                source, source_id, repo, cache_write="shared", check=check
            )
        except SupersededError:
            raise
        except MCPAuthRequired:
            # The server refused the sign-in, and it could not be renewed: clear it,
            # unless a newer one was stored meanwhile, and go on to Phase B.
            try:
                await check.clear_refused_sign_in()
            except SupersededError:
                raise
            except SignInReplacedError:
                return {
                    "status": "error",
                    "error": "The sign-in changed during the check. Reconnect to try again.",
                }
            except Exception:
                # Best-effort: a new sign-in replaces the old one anyway.
                logger.debug("could not clear the sign-in of %s", source_id, exc_info=True)
            source = source.model_copy(update={"secrets": without_sign_in(source.secrets)})
            # fall through to Phase B
        except Exception as e:
            # No answer, a network failure, a sign-in server that is down, a protocol
            # mismatch: nothing says the sign-in is bad, so it stays (sortie 36, DD4).
            return {"status": "error", "error": f"{type(e).__name__}: {e}"}

    # Phase B: kick OAuth flow with consent_url_future. Pass
    # allow_dcr_bootstrap=True so the factory constructs a provider even
    # when dcr_credentials is absent — the SDK runs DCR + auth in one
    # round-trip via MCPSourceTokenStorage.get_client_info → None →
    # OAuthClientProvider's discovery + DCR fallback. This is the
    # source-creation-time happy path: operator saves a fresh source,
    # the save connects, SDK does the registration + consent + token exchange.
    #
    # Close what was opened meanwhile (the pool must not hand out a client with the old
    # provider), then make sure the row is still ours: closing can take seconds.
    await _evict_all_for_source(source_id)
    await check.ensure_current()

    consent_url_future: asyncio.Future[str] = asyncio.get_running_loop().create_future()
    test_csid = f"test:{source_id}"

    provider = build_oauth_provider_for_source(
        source,
        repo,
        test_csid,
        source_id=source_id,
        tool_call_id=None,
        resource_metadata_url=None,
        consent_url_future=consent_url_future,
        allow_dcr_bootstrap=True,
        sign_in_number=check.sign_in_number,
    )
    if provider is None:
        # With allow_dcr_bootstrap=True, the only way provider is None is
        # chat_session_id is None — but we passed a synthetic test_csid,
        # so this branch is unreachable. Defensive return.
        return {"status": "error", "error": "OAuth provider construction failed"}

    server_url = source.config.get("url", "")

    def _is_credentials_rejection(exc: Exception) -> bool:
        """DD4 path (c): a failed ``/register`` with no discovered OAuth metadata, after
        this request's operator-header requests already got 401."""
        from mcp.client.auth import OAuthClientProvider, OAuthRegistrationError

        if not rejection_evidence or not configured_names(source):
            return False
        if not isinstance(exc, OAuthRegistrationError):
            return False
        # mcp 2.4 puts "No usable authorization server metadata ..." in front of it.
        if "Registration failed:" not in str(exc):
            return False
        if not isinstance(provider, OAuthClientProvider):
            return False
        ctx = provider.context
        return ctx.protected_resource_metadata is None and ctx.oauth_metadata is None

    async def _drive_flow_test() -> None:
        """Hit the source URL with the provider attached; SDK runs auth flow."""
        # Lazy import; both versions are read at call time (DD10).
        from mcp.types.version import LATEST_MODERN_VERSION

        from the_one import mcp as the_one_mcp

        if signin_via_discover:
            # DD10 amendment: entered from DD9's fall-through, so the server
            # already rejected `initialize` — trigger sign-in with discover.
            version = LATEST_MODERN_VERSION
            body: dict[str, Any] = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "server/discover",
                "params": {},
            }
        else:
            version = the_one_mcp._HANDSHAKE_OFFER_VERSION
            body = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": version,
                    "clientInfo": {"name": "the-one", "version": "0.1"},
                    "capabilities": {},
                },
            }
        try:
            async with _api.httpx2.AsyncClient(auth=provider, timeout=30.0) as client:
                await client.post(
                    server_url, json=body, headers=_api._oauth_driver_headers(version)
                )
        except Exception as exc:
            if not consent_url_future.done():
                if _is_credentials_rejection(exc):
                    consent_url_future.set_exception(_conn._CredentialsRejectedSignal())
                else:
                    consent_url_future.set_exception(
                        RuntimeError(f"auth flow failed before consent_url surfaced: {exc}")
                    )
            else:
                # The type only: an exception's text may quote what a server sent.
                logger.info("MCP sign-in for %s was not saved: %s", source_id, type(exc).__name__)

    task = asyncio.create_task(_drive_flow_test())
    _inflight_resume_tasks.add(task)
    task.add_done_callback(_inflight_resume_tasks.discard)

    try:
        consent_url = await asyncio.wait_for(
            asyncio.shield(consent_url_future), timeout=_api._TEST_CONNECT_TIMEOUT
        )
    except asyncio.TimeoutError:
        return {"status": "error", "error": "consent_url_timeout"}
    except _conn._CredentialsRejectedSignal:
        await _conn._clear_auth_posture(check)
        rejected = MCPCredentialsRejected(source_id=source_id, source_name=source.name)
        return {"status": "error", "error": f"MCPCredentialsRejected: {rejected}"}
    except Exception as e:
        return {"status": "error", "error": f"auth_flow_error: {e}"}

    state = parse_qs(urlsplit(consent_url).query).get("state", [""])[0]
    return {
        "status": "auth_required",
        "consent_url": consent_url,
        "sign_in_id": oauth_state.sign_in_id(state),
    }
