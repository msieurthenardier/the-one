# Squawk 0515: Deleting one chat does not stop its running turn

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-17
**Completed**: —

## Report
Deleting a single chat while its agent is mid-turn removes the chat's row and its cached session, but the turn keeps running: its model calls and tool calls go on until the turn ends by itself, for a chat that no longer exists. Agent delete and the daily purge sweep do stop running turns; the one-chat delete does not. Squawk 0429 is the same gap on the agent's Purge now. Found during Mission 41 Flight 1 design; that flight stops a deleted chat's sub-agents but leaves the turn itself as it is.

## Evidence
- `the_one/interfaces/web/app.py` — the WebSocket `delete_session` action removes the subscriber, does `del _sessions[sid]` and `repo.delete(sid)`; it never calls `_cancel_session_tasks` or `_evict_deleted_sessions`.
- `the_one/interfaces/web/api.py::delete_chat_session` (`DELETE /api/chat/sessions/{session_id}`) calls `repo.delete(session_id)` and nothing else.
- `the_one/interfaces/web/app.py::_evict_deleted_sessions` cancels the chat's in-flight tasks, waits up to 5 seconds, broadcasts `session_deleted` and evicts; agent delete and the purge sweep use it.

## Corrective Action
*(written at completion)*

Suggested direction: both delete sites go through `_evict_deleted_sessions([sid])` after the row is deleted, as agent delete does. Complete it together with squawk 0429 (same helper, same test shape).

## Verification
A test like sortie 20's AC8 in `tests/test_agent_delete_cascade.py`: with a cached session and an in-flight task, each delete site cancels the task and the id leaves `_sessions`.

## Sign-Off
*(written at completion)*
**Reviewer**: —
**Verdict**: —
**Commit**: —
