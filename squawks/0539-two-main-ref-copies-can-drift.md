# Squawk 0539: The two copies of main_ref can drift apart

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-22
**Completed**: —

## Report
Sortie 32 copied `main_ref` and `_ref_exists` into `scripts/test_history/common.py` so that test history never imports `scripts.gate` (a guard test enforces the direction). The other copy is in `scripts/gate/diff.py`. The two already differ in how they read git's answer, and nothing checks that they agree. Raised by the sortie 32 Reviewer and both debrief interviews.

## Evidence
- `scripts/gate/diff.py:61` `_ref_exists`: `bool(git(repo, "rev-parse", ..., check=False).strip())`.
- `scripts/test_history/common.py:111` `_ref_exists`: `git(repo, "rev-parse", ...) not in (None, "")`.
- `tests/test_gate_isolation.py::test_history_never_imports_the_gate` forbids sharing one copy across the boundary.

## Corrective Action
*(written at completion)*
Suggested: one test that builds a scratch repo with and without `origin/main` and `main` and asserts both functions return the same ref. Moving one copy to a neutral module is a design change, not this squawk.

## Verification
The new test passes, and fails when one copy's fallback order is changed by editing.

## Sign-Off
*(written at completion)*
