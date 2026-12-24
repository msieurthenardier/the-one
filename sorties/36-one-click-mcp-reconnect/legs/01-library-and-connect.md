# Leg: library-and-connect

**Status**: completed
**Sortie**: [One-click MCP reconnect](../flight.md)

## Objective
The app runs on `mcp` 2.4.0 with new sign-ins renewable, every connection check starts fresh, and no sign-in can follow a changed address or outlive a sign-out. The page keeps its present controls.

## Inputs
- The flight's DD1 to DD5 and DD7. The body of `test/connect`, `recordable` and `record_era` stay until leg 2.
- The spike's patch and findings: scratchpad `s36/spike.patch`; both library versions unpacked in scratchpad `mcpw/`.

## Acceptance Criteria
- [x] `mcp` and `mcp-types` are 2.4.0 in `pyproject.toml` and `uv.lock`, and nothing else in the lock moves. The hold comment and the "Held packages" row go.
- [x] After a restart (fresh provider, `interactive=False`), an expired sign-in stored by this version renews with no prompt. One stored by 2.3 ends in `MCPAuthRequired`, not an error.
- [x] `set_tokens` leaves no field of an earlier token set behind.
- [x] A lost session is recognised for a plain 404 and for a 404 with the server's own JSON error.
- [x] A save that changes `type` or `url` drops every managed sign-in key, also when the row has no `_cache`. A changed command or arguments drops the stored tools.
- [x] A sign-in, and a renewal, that began before an address change or a sign-out stores nothing, leaves the saved row as the user saved it and reports failure. A server standing at the new address never receives the old token (read from what that server recorded).
- [x] `test/connect` closes open connections first, ignores the stored posture as a shortcut, and on failure leaves the tools and per-agent lists in place.
- [x] A check whose row changed meanwhile writes nothing, clears nothing, starts no sign-in and answers `superseded`.
- [x] A signed-in server that does not answer in time keeps its sign-in.
- [x] A rejected key on a server without sign-in gives the credentials error and no client registration. (Met once the server is known to need no sign-in. The first check of a server still makes one refused registration, as before; accepted, see the log's Anomalies.)
- [x] `DELETE .../connection` cannot revert a save that lands while it runs.
- [x] `test/connect` refuses self-configuration rows.
- [x] A test pins that the self-configuration tools' schemas carry no generated `title`; the diff against 2.3 is in the flight log.
- [x] `WARN_URL` no longer says the sign-in is sent to the new address.

## Verification Steps
- Each race test forces its order with events, not sleeps, and is shown to fail without its fix.
- Browser files for the MCP editor and chat sign-in, both engines.
- The unit tier once at the end. No gate in this leg.

## Edge Cases
- The page today does not know `superseded`: until leg 2 it must not show it as an error with an empty text. Give the answer a plain `error` sentence too.
- `set_client_info` is a writer as well as `set_tokens`.
- A chat sign-in resumed through `api.py` (`_evict_all_for_source` then reconnect) must still work after a renewal: the sign-in number changes only on sign-out and on an address change.
- `the_one/interfaces/web/api.py` and the test files have size ceilings (`tests/test_python_module_size.py`); prefer a small new module.

## Files Affected
`pyproject.toml`, `uv.lock`, `the_one/mcp/oauth/`, `the_one/mcp/client.py`, `the_one/mcp/service.py`, `the_one/db/repositories.py`, `the_one/interfaces/web/mcp_connection_*.py`, `the_one/gleepglorp/kinds/mcp_server.py`, `the_one/agents.md`, `the_one/mcp/README.md`, and their tests.
