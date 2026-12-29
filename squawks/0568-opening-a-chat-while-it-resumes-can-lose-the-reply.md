# Squawk 0568: Opening a chat while it resumes after a sign-in can lose the resumed work

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-28

## Report
When a chat pauses for a sign-in and then carries on, opening or reloading that chat before the resumed turn finishes can lose what the agent did after the sign-in. Traced in the code by the sortie 39 reviewer, not reproduced. The window is the length of the resumed turn, and finishing a sign-in is a likely moment to return to the chat.

## Evidence
- `the_one/interfaces/web/mcp_oauth_flow.py` starts `_resume_paused_session(session)` with a bare `asyncio.create_task`.
- `the_one/interfaces/web/app.py::_restore_session` keeps the cached session only while `is_session_processing` or `_session_inflight` says a turn is running. The resume task is not registered in `_session_inflight`.
- Otherwise the join rebuilds the agent from the database and replaces `session.agent`. The resume keeps running on the old agent, and its settle code and `_save_session_to_db(session)` then read the new one.

- The resume does not take the chat's lock either (checked 2026-12-28): `_schedule_resume` tracks it only in its own `_resuming` set, which `_restore_session` does not read.

## Corrective Action

## Verification
A test joins the chat while a resumed turn is still running, and the resumed messages are saved and shown. If the fix needs a design choice about locks, escalate this to a sortie.
