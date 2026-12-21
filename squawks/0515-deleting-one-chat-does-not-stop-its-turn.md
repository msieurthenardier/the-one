# Squawk 0515: Deleting one chat does not stop its running turn

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-17
**Completed**: 2026-12-20

## Report
Deleting a single chat while its agent is mid-turn removes the chat's row and its cached session, but the turn keeps running: its model calls and tool calls go on until the turn ends by itself, for a chat that no longer exists. Agent delete and the daily purge sweep do stop running turns; the one-chat delete does not. Squawk 0429 is the same gap on the agent's Purge now. Found during Mission 41 Flight 1 design; that flight stops a deleted chat's sub-agents but leaves the turn itself as it is.

## Evidence
- `the_one/interfaces/web/app.py` — the WebSocket `delete_session` action removes the subscriber, does `del _sessions[sid]` and `repo.delete(sid)`; it never calls `_cancel_session_tasks` or `_evict_deleted_sessions`.
- `the_one/interfaces/web/api.py::delete_chat_session` (`DELETE /api/chat/sessions/{session_id}`) calls `repo.delete(session_id)` and nothing else.
- `the_one/interfaces/web/app.py::_evict_deleted_sessions` cancels the chat's in-flight tasks, waits up to 5 seconds, broadcasts `session_deleted` and evicts; agent delete and the purge sweep use it.

## Corrective Action
Mission 41 Flight 3 leg 1. `DELETE /api/chat/sessions/{id}` calls `_evict_deleted_sessions([id])` after the row delete succeeds (a 404 evicts nothing). The WebSocket `delete_session` deletes the row, removes the calling socket from the chat's subscribers, then calls `_evict_deleted_sessions([sid])` (which now does the cache pop, cancels the turn from any window, stops the sub-agents and tells the remaining windows); the branch's own `del _sessions[sid]` and `stop_chat` are gone. Accepted: the eviction runs after the row delete, as agent delete does, so a turn saving during its cancel window could write.

Suggested direction (original): both delete sites go through `_evict_deleted_sessions([sid])` after the row is deleted, as agent delete does. Complete it together with squawk 0429 (same helper, same test shape).

## Verification
Done in `tests/test_subagents_wiring_sites.py` (`test_the_websocket_delete_cancels_the_running_turn_and_tells_the_other_window`, `test_the_rest_delete_cancels_the_running_turn`: a held turn task in `_session_inflight` is cancelled, the id leaves `_sessions`, no chat row is left; the deleting socket and a second subscribed socket each get one `session_deleted`) and `tests/test_ws_start_session.py::TestLeave::test_the_bound_socket_deleting_its_chat_gets_one_session_deleted`. Falsified (each fails with its eviction call removed). Planned: a test like sortie 20's AC8 in `tests/test_agent_delete_cascade.py`: with a cached session and an in-flight task, each delete site cancels the task and the id leaves `_sessions`.

## Sign-Off
*(written at completion)*
**Reviewer**: Mission 41 Flight 3 flight Reviewer (Sonnet, security-sensitive tier), 2026-12-20
**Verdict**: confirmed
**Commit**: the Mission 41 Flight 3 flight commit (`flight/3: Sub-agents left running`) on `flight/03-sub-agents-left-running`; its sha is recorded in the flight log
