# Squawk 0566: The "ran out of room" notice goes missing during the next turn

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-28

## Report
Reload a chat while the turn after a cut-off reply is running, and the older reply's "ran out of room" notice is missing. It comes back at the next join after that turn ends. Traced in the code, not reproduced.

## Evidence
`the_one/interfaces/web/_cut_off.py::send_cut_off` never adds the event to `Session.history`, and `the_one/interfaces/web/app.py::_restore_session` returns the cached session while a turn runs. Sortie 39 fixes the same gap for `step_limit` (DD3). Sortie 39 Architect review, issue 2.

## Corrective Action

## Verification
A test joins during the turn after a cut-off reply, and the history holds one `cut_off` event. `tests/test_cut_off_notice.py::test_cut_off_is_broadcast_only` changes with it.
