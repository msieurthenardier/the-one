# Squawk 0446: A refused MCP connect logs a cross-task cancel-scope traceback

**Status**: deferred
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-28
**Completed**: —

## Report
Every MCP connect that fails inside the SDK's auth flow (since sortie 22, every pool connection whose stored token cannot be refreshed: a `SignInNotAvailable` refusal) leaves the app log an ERROR traceback: "Task exception was never retrieved … coro=<async_generator_athrow> … RuntimeError('Attempted to exit cancel scope in a different task than it was entered in')". Nothing user-visible breaks (the turn pauses as designed), but production now logs one per stale-token pause, and the abandoned transport is only reclaimed by garbage collection. Seen in production on 2026-11-27 18:02:24 and in the sortie 22 HAT (routine run 14:38:25, chat 14:40:54, dev instance on port 8490).

Reproduce: an OAuth MCP source with `dcr_credentials`, an expired stored token and a refresh the AS rejects (`OAuthASStub(refresh_status=400)`); run a tool call through the pool and check the log.

## Evidence
- `the_one/mcp/client.py::_connect_once`, the `except asyncio.CancelledError` arm: on a recorded 401 it sets `self._transport_stack = None` and `self._session = None` and raises `MCPAuthRequired` without closing the stack, so the `streamable_http_client` async generator is later finalised by the event loop's asyncgen hook in another task.
- Traceback frames: `anyio/_backends/_asyncio.py:847 in __aexit__`, `mcp/client/streamable_http.py:355 _run_request_post` → `:370 _handle_post_request`.
- Leg 1 of sortie 22 found the same abandoned scope cancelling the next await on the connecting task (Test connection Phase A was moved onto its own task for it).

Likely direction: close (or explicitly `aclose()` with the cancel absorbed) the transport stack on the task that opened it before raising `MCPAuthRequired`, so nothing is left for the finaliser. `client.py` is at its size ceiling (1171): the change may need a helper module or a ceiling raise with a reason.

## Corrective Action

## Verification

## Sign-Off
**Reviewer**:
**Verdict**:
**Commit**:

## Disposition
**Deferred**: found in the sortie 22 HAT, out of its scope (the cleanup lives in `MCPClient`'s connect path, not the sign-in lifecycle); revisit at the next squawk turnaround.
