# Squawk 0526: Restoring a chat paused for a sign-in rebuilds its agent and drops the pause

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-20
**Completed**: —

## Report
A chat whose turn paused for an MCP sign-in holds the paused tool calls on its cached agent (`_deferred_tool_calls`). A paused chat is not "busy" (no turn holds the lock, none is in flight), so `_restore_session` rebuilds the cached session's agent from the current config, and the rebuilt agent has no deferred calls. Anything that restores the chat while it waits for the sign-in drops the pause: a routine run on that chat (through `_RoutineTurnHost.get_or_restore`), and possibly a second window joining it. The resume after the sign-in then finds nothing to resume. Found by Mission 41 Flight 3's design review (cycle 2, H2); Flight 3 avoids it for its own wake turns by checking the pause before restoring.

## Evidence
- `the_one/interfaces/web/app.py::_restore_session`: skips the rebuild only when `is_session_processing(session_id)` or `_session_inflight` has the id; otherwise `agent = await factory.create(...)` replaces the cached agent.
- `app.py::_get_or_restore_session` delegates to it on every call; `_RoutineTurnHost.get_or_restore` calls that.
- The pause lives only on the agent (`_deferred_tool_calls`), and `mcp_oauth_flow._schedule_resume` resumes the cached session's agent.

## Corrective Action
*(written at completion)*

Suggested: in `_restore_session`, treat a cached session whose agent has deferred tool calls like a busy one (return it as is). Check first whether the join path relies on the rebuild while paused; if so, escalate.

## Verification
A unit test: pause a chat for a sign-in, restore it through the routine host, and the cached agent still has its deferred calls; a resume then completes.

## Sign-Off
*(written at completion)*
**Reviewer**: —
**Verdict**: —
**Commit**: —
