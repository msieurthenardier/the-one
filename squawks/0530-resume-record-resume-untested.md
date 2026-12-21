# Squawk 0530: No test checks that the web resume records the chat's resume

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-21
**Completed**: —

## Report
`_resume_paused_session` calls `_read_state.record_resume(get_connection, session)` (M38's read state: a resumed turn's reply must count toward unread correctly). No test asserts the call: removing it leaves the suite green. Mission 41 Flight 3's fix pass 1 added one, but it was deleted as redundant because it mostly tested its own stub. Found at the Mission 41 Flight 3 debrief.

## Evidence
- `the_one/interfaces/web/app.py:3357` — `_read_state.record_resume(get_connection, session)` in `_resume_paused_session`.
- `record_resume` appears in `tests/` only in `tests/test_read_state.py` (the function's own tests, around lines 299 and 308); `_resume_paused_session` is exercised in `tests/test_cut_off_notice.py` and `tests/test_last_usage_persistence.py` without checking the call.

## Corrective Action
*(written at completion)*

Suggested: one test that drives `_resume_paused_session` on a paused chat with `record_resume` replaced by a recording stand-in (no mock library, per the project's test patterns) and asserts it was called once with that session.

## Verification
The new test passes, and fails when the call is removed (falsified).

## Sign-Off
*(written at completion)*
**Reviewer**: —
**Verdict**: —
**Commit**: —
