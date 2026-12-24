"""MCP connection routes and the connection builders, split out of ``api.py`` (Mission 37 F2 L1).

The router has no prefix; ``api.py`` attaches it to ``api.router`` (prefix ``/api``) at the
bottom of that module. Handlers reach ``api.py`` helpers through ``_api`` at call time, so
tests that patch ``the_one.interfaces.web.api.get_connection`` or ``.httpx2`` and friends still
apply. The two large connection-check functions (``_connect_with_tokens`` and
``_test_mcp_connection_inner``) live in ``mcp_connection_flow.py``, which reaches the builders
below through this module at call time.

The names tests and ``mcp_agent_test.py`` reach here by identity or patch: ``_SIGNIN_REQUIRED``
(defined once), ``_build_and_test_no_auth_mcp``, ``_build_and_test_stdio_mcp``,
``_persist_oauth_posture`` and ``_clear_auth_posture``.
"""

from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING, Any, Literal

from fastapi import APIRouter, HTTPException, Request

from the_one.db.models import MCPSource
from the_one.interfaces.web.mcp_connection_check import (
    SUPERSEDED,
    ConnectionCheck,
    SupersededError,
    list_and_store,
    save_cache,
)
from the_one.interfaces.web.mcp_connection_flow import _test_mcp_connection_inner
from the_one.mcp._era import forget_era
from the_one.mcp.oauth.sign_ins import end_pending, raise_number
from the_one.mcp.oauth.storage import without_sign_in
from the_one.mcp.service import config_without_cache
from the_one.self_configuration.constants import is_surface_row

if TYPE_CHECKING:
    from the_one.db.repositories import MCPSourceRepository


class _ApiModule:
    """Call-time lookup of ``api.py`` names (no import at load: ``api`` imports this module)."""

    def __getattr__(self, name: str) -> Any:
        from the_one.interfaces.web import api

        return getattr(api, name)


_api = _ApiModule()

router = APIRouter()


@router.delete("/mcp-sources/{source_id}/connection")
async def reset_mcp_connection(source_id: str) -> dict[str, str]:
    """Sign out of an MCP server and forget what it said (the page's Sign out).

    Drops every key in ``OAUTH_MANAGED_SECRET_KEYS`` and ``config["_cache"]`` from the row
    as stored at this instant, so a save that lands meanwhile is kept. The sign-in number
    is raised in the same transaction: a sign-in or a renewal still running can store
    nothing afterwards (sortie 36, DD7). Then the pending sign-ins fail, the open
    connections close, and the per-agent tool lists and the remembered protocol go.

    The next check runs a fresh sign-in (client registration, consent, token exchange).
    Idempotent. A stdio source has no sign-in; for one, only the tools list and the
    remembered protocol go.
    """
    from the_one.mcp._pool import _evict_all_for_source

    async def committing(_conn: Any) -> None:
        raise_number(source_id)

    repo = await _api._mcp_repo()
    try:
        await repo.update_in_txn(
            source_id,
            lambda row: row.model_copy(
                update={
                    "secrets": without_sign_in(row.secrets),
                    "config": config_without_cache(row),
                }
            ),
            on_commit=committing,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail=f"MCP source not found: {source_id}") from None
    end_pending(source_id)
    await _evict_all_for_source(source_id)
    await _api._drop_source_agent_tool_cache(repo, source_id)
    forget_era(source_id)
    return {"status": "ok"}


# Returned by ``_build_and_test_no_auth_mcp`` (only when ``from_fallthrough``) when
# the negotiating SDK path hit a 401: the route then continues into Phase B.
_SIGNIN_REQUIRED: Any = object()


async def _persist_oauth_posture(check: ConnectionCheck) -> None:
    """Persist ``_cache.auth_posture = "oauth"`` (best-effort).

    Shared by Phase 0's probe-``oauth`` branch and DD9's fall-through when the
    SDK path hits a 401, so a Phase B failure still leaves a definitive signal
    for the pool worker.
    """
    await save_cache(check.repo, check.source_id, check, {"auth_posture": "oauth"})


async def _clear_auth_posture(check: ConnectionCheck) -> None:
    """Remove ``_cache.auth_posture`` (best-effort).

    Used when Phase B proves a rejected key and no request ever succeeded: the app
    does not know what the server is, so the next check classifies it fresh.
    """
    await save_cache(check.repo, check.source_id, check, {}, delete=("auth_posture",))


class _CredentialsRejectedSignal(Exception):  # noqa: N818
    """Private sentinel set on Phase B's ``consent_url_future`` when its failed ``/register``
    plus the absence of any discovered OAuth metadata proves the server rejected the operator's
    headers and offers no sign-in (DD4 path (c))."""


async def _build_and_test_no_auth_mcp(
    source: MCPSource,
    source_id: str,
    repo: MCPSourceRepository,
    *,
    from_fallthrough: bool = False,
    cache_write: Literal["none", "shared", "shared_no_posture"] = "shared",
    classify: bool = False,
    check: ConnectionCheck | None = None,
) -> dict[str, Any]:
    """Connect + list_tools against a no-auth streamable-http MCP source.

    F9 L1 Shape C helper: extracted so both Phase 0 success branches
    (probe-verdict no_auth AND cached-hint no_auth) share one code path.
    Mirrors the Phase A success branch's persistence shape — tools +
    capabilities + last_updated + auth_posture all land in
    ``source.config._cache``.

    NEVER engages Phase B from this helper: a no_auth verdict is
    definitive; if MCPClient still raises (transport down, capability
    missing, version mismatch), surface the error inline.

    Args:
        source: The MCPSource to connect to (an agent's test passes its effective one).
        source_id: The persisted source id used for cache writebacks.
        repo: The repo for cache persistence.
        from_fallthrough: True only when entered from the DD9 fall-through
            (probe verdict ``unexpected_status``). A 401 then returns the
            ``_SIGNIN_REQUIRED`` sentinel instead of the race-branch error.
        cache_write: Sortie 09 DD6. ``"shared"`` (default) writes the shared
            ``_cache`` fields including ``auth_posture: "no_auth"``;
            ``"shared_no_posture"`` writes the same fields without
            ``auth_posture``; ``"none"`` writes nothing.
        classify: Sortie 09 DD3. With ``from_fallthrough`` also true, only an
            ``MCPAuthRequired`` returns ``_SIGNIN_REQUIRED``; an
            ``MCPCredentialsRejected`` (a bare 401 to configured headers) is the
            normal error dict. False keeps the fold of both into the sentinel.
        check: The Library check this run belongs to (sortie 36): its writes are
            guarded and ``SupersededError`` passes through. ``None`` for the
            agent's own test.

    Returns:
        ``{status: "ok", tools, capabilities}`` on success, or
        ``{status: "error", error}`` on any failure.
    """
    from the_one.mcp.client import MCPClient
    from the_one.mcp.errors import (
        MCPAuthRequired,
        MCPCapabilityMissing,
        MCPConnectionError,
        MCPCredentialsRejected,
        MCPVersionMismatch,
    )

    async def connect() -> dict[str, Any]:
        async with MCPClient(
            source=source, auth_provider=None, fresh_negotiation=True, record_era=False
        ) as client:
            return await list_and_store(
                client,
                source_id,
                repo,
                check=check,
                write=cache_write != "none",
                extra={"auth_posture": "no_auth"} if cache_write == "shared" else None,
            )

    try:
        # On its own task, as `_connect_with_tokens` does and for its reason: a server that
        # is down leaves the SDK's cancelled scope on the task that connected, which would
        # cancel this route at its next `await` (a 500 instead of the reason).
        return await asyncio.ensure_future(connect())
    except SupersededError:
        raise
    except (MCPAuthRequired, MCPCredentialsRejected) as e:
        if from_fallthrough and not (classify and isinstance(e, MCPCredentialsRejected)):
            # A bare 401 from a server that may still be OAuth-only (2026-07-28 with no
            # metadata): Phase B decides with its own discovery evidence.
            return _SIGNIN_REQUIRED
        if isinstance(e, MCPCredentialsRejected):
            # Path (a): cached no_auth, key now rejected. Posture stays no_auth.
            return {"status": "error", "error": f"{type(e).__name__}: {e}"}
        # Defensive: probe said no_auth but server now wants auth (race).
        return {"status": "error", "error": f"{type(e).__name__}: {e}"}
    except (MCPConnectionError, MCPVersionMismatch, MCPCapabilityMissing) as e:
        return {"status": "error", "error": f"{type(e).__name__}: {e}"}
    except Exception as e:
        # F9 L2 vibing: defense-in-depth catch-all. Any exception escaping the
        # typed catches above (e.g. asyncio.CancelledError leaking from
        # MCPClient cleanup, or any other unexpected runtime error) is
        # converted to a 200-response error envelope rather than allowed to
        # escape the route as a 500 with HTML body. The frontend's resp.ok
        # check is a parallel guard; this ensures the JSON contract holds.
        return {"status": "error", "error": f"{type(e).__name__}: {e}"}


async def _build_and_test_stdio_mcp(
    source: MCPSource,
    source_id: str,
    repo: MCPSourceRepository,
    *,
    cache_write: Literal["none", "shared", "shared_no_posture"] = "shared",
    check: ConnectionCheck | None = None,
) -> dict[str, Any]:
    """Connect + list_tools against a stdio MCP source.

    ``cache_write`` (sortie 09 DD6): ``"none"`` writes no cache field; both
    ``"shared"`` and ``"shared_no_posture"`` write today's fields (stdio never
    writes ``auth_posture``).

    F9 L2 D1 sibling of ``_build_and_test_no_auth_mcp``: stdio has no
    OAuth concept (no Phase 0 / Phase A / Phase B), so the Test path is
    structurally a single transient-client lifecycle. Mirrors the
    no-auth-http helper's persistence shape for tools + capabilities +
    last_updated. Does NOT write ``auth_posture`` — that field is an
    HTTP-path concept (Shape C) that does not generalize to stdio (no
    HTTP probe surface; "no auth" is the only stdio mode).

    The transient client teardown path runs through the F4/F6.6
    lifecycle that has been verified clean post-F6.6 cleanup-deadlock
    fix; caplog is expected to be free of ``MCPClient.disconnect``
    warnings across this path.

    Args:
        source: The MCPSource to connect to (an agent's test passes its effective one).
        source_id: The persisted source id used for cache writebacks.
        repo: The repo for cache persistence.
        check: As for ``_build_and_test_no_auth_mcp``.

    Returns:
        ``{status: "ok", tools, capabilities}`` on success, or
        ``{status: "error", error}`` on any failure.
    """
    from the_one.mcp.client import MCPClient
    from the_one.mcp.errors import (
        MCPAuthRequired,
        MCPCapabilityMissing,
        MCPConnectionError,
        MCPVersionMismatch,
    )
    from the_one.platform.sandbox.errors import SandboxError

    try:
        async with MCPClient(
            source=source, auth_provider=None, fresh_negotiation=True, record_era=False
        ) as client:
            return await list_and_store(
                client, source_id, repo, check=check, write=cache_write != "none"
            )
    except SupersededError:
        raise
    except MCPAuthRequired as e:
        # Defensive: stdio shouldn't surface auth-required, but if a server
        # somehow does, surface it as a regular error rather than crashing.
        return {"status": "error", "error": f"{type(e).__name__}: {e}"}
    except (MCPConnectionError, MCPVersionMismatch, MCPCapabilityMissing, SandboxError) as e:
        return {"status": "error", "error": f"{type(e).__name__}: {e}"}
    except Exception as e:
        # F9 L2 vibing: defense-in-depth catch-all. Stdio teardown can leak
        # asyncio.CancelledError from MCPClient._safe_cleanup under certain
        # failure modes (Architect is fixing that root cause separately).
        # Until then — and as a permanent guard against any other unexpected
        # runtime error — convert escaping exceptions into a 200-response
        # error envelope so the route's JSON contract holds and the frontend
        # can render a useful message instead of choking on an HTML 500.
        return {"status": "error", "error": f"{type(e).__name__}: {e}"}


@router.post("/mcp-sources/{source_id}/test/agent")
async def test_mcp_connection_as_agent(source_id: str, request: Request) -> dict[str, Any]:
    """Sortie 09 DD6: connect with an agent's own credentials; see
    ``interfaces/web/mcp_agent_test.py``."""
    from the_one.interfaces.web.mcp_agent_test import run_agent_test

    return await run_agent_test(source_id, request)


@router.post("/mcp-sources/{source_id}/test/connect")
async def test_mcp_connection(source_id: str) -> dict[str, Any]:
    """Connect to the saved server and record the outcome (``_cache.last_check``).

    The Reconnect button of the MCP server page, which also runs it after every save. It
    takes no body. The one write point for the record. See
    :func:`_test_mcp_connection_inner` for the check itself.

    Sortie 36: an answer about a row that was saved, signed out or deleted meanwhile is
    not recorded; it is ``{"status": "superseded"}`` with a plain ``error``. On success the
    agents' own tool lists are dropped (the Test in an agent's Tools tab fills its list
    again); on failure every stored list stays.
    """
    repo = await _api._mcp_repo()
    try:
        check = await ConnectionCheck.start(repo, source_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"MCP source not found: {source_id}") from None
    if is_surface_row(check.source):
        raise HTTPException(
            status_code=422,
            detail=[
                {
                    "loc": ["source_id"],
                    "msg": "This server is managed by the Self-configuration tab and "
                    "has no connection to check.",
                    "type": "value_error",
                }
            ],
        )
    try:
        result = await _test_mcp_connection_inner(check)
        status = result.get("status")
        if status in _RECORDED_CHECK_STATUSES:
            last_check = {"status": status, "at": time.time()}
            await save_cache(repo, source_id, check, {"last_check": last_check})
        else:
            await check.ensure_current()
    except SupersededError:
        return dict(SUPERSEDED)
    if status == "ok":
        await _api._drop_source_agent_tool_cache(repo, source_id)
    return result


_RECORDED_CHECK_STATUSES = frozenset({"ok", "error", "auth_required"})
