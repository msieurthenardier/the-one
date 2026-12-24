# Leg: one-reconnect-button

**Status**: completed
**Sortie**: [One-click MCP reconnect](../flight.md)

## Objective
The MCP server page has one Reconnect button and a Sign out, connects after every save, and shows the MCP logo in the Library list.

## Inputs
- Leg 1: `test/connect` starts fresh, answers `superseded`, and guards its writes.
- The flight's approved mockup (layout A) and its table of states.

## Acceptance Criteria
- [x] Reconnect sits on the status line, for local and remote servers. Test (header), Forget tools list and Reset connection are gone, with their code, styles and test ids.
- [x] Reconnect on a connected, a failed and a never-connected server ends with the new result and the new tools list. A failure keeps the old list and says when it last connected.
- [x] A create and every save connect without a click, for local programs too. The save itself does not wait for the connection.
- [x] A sign-in needed after Reconnect opens the window. After a save it shows a **Sign in** button.
- [x] With unsaved changes Reconnect is disabled and the note "Save to reconnect" is tied to it for screen readers.
- [x] A save during a running check, and during an open sign-in, starts a new check. The old run shows nothing, releases nothing and moves no focus.
- [x] A change approved from GleepGlorp reconnects the open page when it has no unsaved edits.
- [x] Sign out shows only when signed in, asks to confirm, and leaves the line at "Not connected" with focus on Reconnect.
- [x] While connecting: "Connecting…" is announced once, and typing or focus elsewhere on the page is not disturbed.
- [x] `test/connect` takes no body; `recordable`, `record_era`, the "Save the new address first" answer from leg 1 and the tests of unsaved values are gone.
- [x] A renewal that fails for a passing reason (no answer, 429 or a 5xx from the sign-in server) keeps the sign-in and shows a connection error. Only a refusal clears it. (Carried from leg 1: with a check on every save, a short outage would otherwise sign the user out.)
- [x] The app guide says that changing the address or type signs out.
- [x] The Library list shows the MCP logo, readable in light and dark. Its source and licence are named in `icons.js`. `server` is removed if unused.
- [x] Words, app guide, README, `agents.md`, the test id registry and the control inventory match (DD10).

## Verification Steps
- Browser tests for each state in the mockup table and each criterion above. The existing MCP files run in Chromium only; the new status line, Sign in button and disabled note also run in WebKit, through the harness's two-engine fixture. The overlap tests hold the server's answer with an event, not a sleep.
- The existing MCP editor, Library and focus files.
- Search for the removed ids and words: none left outside release notes and history.
- The unit tier once at the end.

## Edge Cases
- The create form is replaced by the saved page; the automatic check runs on the new page only.
- Leaving the page during a check, and coming back.
- A legacy server type has no connection: no Reconnect, no automatic check.
- The "Set per agent" server: its missing-value message is a normal result, not a failure of the save.
- Narrow window: the line wraps without hiding the button.

## Files Affected
`static/js/areas/studio/mcp-connection-status.js`, `mcp-server-editor.js`, `mcp-glue.js`, `mcp-oauth-consent.js`, `mcp-editor-follow.js`, `library-pane.js`, `static/js/icons.js`, CSS, `mcp_connection_api.py`, `mcp_connection_flow.py`, `gleepglorp/guide/mcp-servers.md`, docs, and their tests.
