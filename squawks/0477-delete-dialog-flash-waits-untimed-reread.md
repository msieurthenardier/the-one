# Squawk 0477: The agent delete dialog's failure flash waits on an untimed re-read

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-07
**Completed**: —

## Report

Mission 38 Flight 3 (HAT fix 2) changed what the agent delete dialog does when a DELETE fails.
- It now re-reads the agent's chat count with `countChats(name)` (`App.store.get('sessions',
  {force: true})`) before showing the error.
- It uses that count to choose between "Some chats were deleted. Try again to finish." and the
  plain text.
- The re-read has no timeout. If it hangs, no error flash appears at all, and the operator
  sees the dialog come back with Delete enabled but is not told the delete failed.
- `countChats` already catches a rejection, returning `null`, so only a hang is affected.

Add a short timeout (a few seconds). On timeout, fall back to the plain error text: the server
detail, or "Delete failed".

## Evidence

- `the_one/interfaces/web/static/js/areas/studio/agent-delete-dialog.js` — `commit` catch handler
  (the `countChats(name).then(...)` before `App.ui.flash`).
- Flight 3 Reviewer note 2; `missions/38-chats-you-can-keep-up-with/flights/03-alignment/flight-debrief.md`,
  Technical.

## Corrective Action
*(written at completion)*

## Verification

`tests/browser/test_flow_agents_delete_dialog.py` gains a case whose routed sessions re-read
never answers. It must show the plain error within the timeout, and be shown to fail without
the timeout. The existing partial and plain-failure tests stay green (`agents` lane).

## Sign-Off
*(written at completion)*
