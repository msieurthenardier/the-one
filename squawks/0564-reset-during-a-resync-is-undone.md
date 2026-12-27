# Squawk 0564: A reset during a chat's re-sync is undone

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-26

## Report
A web chat that a connector wrote to gets a freshly built agent at its next turn, which can take up to 10 seconds. `/reset` does not wait for the chat's lock, so a reset in that time is undone: the new agent brings the old history back. Traced in the code, not reproduced. It needs a connector message and a reset at almost the same moment.

## Evidence
`the_one/agent/chat_prefix.py::refresh_agent` awaits the build, then puts an agent holding the stored chat on the session. Sortie 38 flight review, cycle 2, note 3.

## Corrective Action

## Verification
A test resets a chat while its agent is being rebuilt, and the chat is empty afterwards.
