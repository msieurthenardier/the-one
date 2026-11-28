# Squawk 0448: Document the MCP/OAuth test fixture checklist and the refusing-connect rule

**Status**: deferred
**Type**: servicing
**Severity**: routine
**Reported**: 2026-11-28
**Completed**: —

## Report
Sortie 22's design reviews spent most of their cycles on the same MCP/OAuth test-construction traps, and leg 1 found a runtime hazard that is written down only in passing. Neither is in `the_one/agents.md` where the next flight will look. Add both now, so the next MCP/OAuth leg starts from buildable tests.

1. **Fixture checklist**, near "Test databases come from the session template":
   - Pause and sign-in behaviour is tested with a real `Agent` plus `FakeLLM` through the real pool, never the scripted `_Agent` stub of `tests/test_routines_runner.py` / `test_routine_turn_path.py` (its `mode="pause"` fakes the pause).
   - Bind a real hex `current_chat_session_id`, or `_entry_worker` substitutes `agent_build_csid`, which refuses anyway and masks the change.
   - Patch `the_one.mcp.oauth.build_oauth_provider_for_source` on the package, not `provider_factory` (`_entry_worker` imports it function-locally from the package).
   - Patch `the_one.mcp._pool.get_connection` / `get_encryptor` and the resolver's own DB imports in `_tool_provider.py`; reuse `tests/_mcp_pool_helpers.py`.
   - Pin `the_one.mcp.MCP_DEFAULT_TIMEOUT_SECONDS` at 10 s or more for "no wait" timing tests.
   - Grep for tests pinning the old behaviour before a leg is `ready` (sortie 22 missed `tests/test_mcp_httpx_guard.py`).
2. **Refusing-connect rule**, in "Project Conventions" (until squawk 0446 removes the hazard): never await a `MCPClient.connect` that can refuse (`SignInNotAvailable`, or any 401-then-cancel path) on a task that keeps working afterwards; run it on its own task, as the pool worker and Test connection Phase A (`mcp_connection_flow._connect_with_tokens`) do.

## Evidence
- `sorties/22-mcp-sign-in-never-leaves-a-chat-waiting/flight-log.md` — leg 1 design review cycles 1-2 and leg 2 cycle 1 (test-buildability findings); "Finding, fixed in scope: Phase A needed its own task".
- `sorties/22-mcp-sign-in-never-leaves-a-chat-waiting/flight-debrief.md` — Recommendations 2 and 4.

## Corrective Action

## Verification

## Sign-Off
**Reviewer**:
**Verdict**:
**Commit**:

## Disposition
**Deferred**: logged from the sortie 22 debrief; revisit at the next squawk turnaround.
