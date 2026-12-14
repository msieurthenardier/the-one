# Squawk 0506: Falsify sortie 28's routine-lock guard tests

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-13

## Report
Sortie 28 (routine locks) landed three security-relevant tests that were never shown to fail without the code they guard. Each guards a boundary the lock depends on: supersede-on-lock is what makes `approve_proposal`'s missing lock check safe, and the two signature tests are the "only the operator can set the lock" boundary. Found in the sortie 28 debrief.

## Evidence
- `tests/test_routines_service.py:test_locking_supersedes_only_that_routines_pending_proposals` — guards the supersede UPDATE in the routine repository's `update` when `locked` turns on.
- `tests/test_routine_tools.py:test_change_routine_has_no_locked_argument` — guards that `change_routine`'s schema and arguments carry no `locked`.
- `tests/test_routines_service.py:test_locked_is_a_keyword_only_argument_never_read_from_data` — guards that `create_routine`/`update_routine` take `locked` only as a keyword argument.
- `sorties/28-routines-the-agent-cannot-change/flight-log.md` lists all three as not falsified.

## Corrective Action
*(to fill: for each test, remove or invert its guard by editing (drop the supersede UPDATE; add `locked` to `change_routine`'s schema or pass it through; read `locked` from `data`), run the test and see it fail, then restore by editing; record each result here. If a test passes with its guard removed, strengthen it so it fails.)*

## Verification
*(to fill)*
