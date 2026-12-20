# Squawk 0524: No test covers Back's last focus fallback in the sub-agent view

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-20
**Completed**: —

## Report
When the sub-agent view closes with Back, focus goes to the control that opened it, else the other opener, else the composer's input, and, if the input is disabled or hidden, the chat's transcript log. The tests and the behavior run cover the first two targets and the composer. Nothing forces the last branch. Carried by Mission 41 Flight 2's leg 3 report and its flight review.

## Evidence
- `the_one/interfaces/web/static/js/areas/chat/subagent-view.js` `focusAfterBack` (about lines 466-479): the final `parentLog.setAttribute('tabindex', '-1'); parentLog.focus();`.
- `tests/browser/test_flow_chats_subagent_view.py`: Back focus tests for the dock name and the composer only.

## Corrective Action
*(written at completion)*

Suggested: one browser test in `tests/browser/test_flow_chats_subagent_view.py` that opens the view, disables the composer the way the app does (for example a chat whose agent is gone, or a busy turn, whichever the app uses), removes the opener, presses Back, and asserts focus is on the transcript log.

## Verification
The new test passes, and fails with the log branch removed (falsified by editing, then restored).

## Sign-Off
*(written at completion)*
**Reviewer**: —
**Verdict**: —
**Commit**: —
