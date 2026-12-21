# Squawk 0527: A second copy of the `app.py` line ceiling fails the gate on every raise

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-21
**Completed**: —

## Report
`tests/test_tool_images_types.py` pins `app.py`'s line count with its own hard-coded number, a second copy of the ceiling that `tests/test_python_module_size.py` ALLOWANCE already enforces. Every time a flight raises the ceiling with a reason, this copy fails the unit tier until someone finds and edits it too. It failed the gate in Mission 41 Flight 3 legs 1 and 3, and needed edits in three flights. Found at the Mission 41 Flight 3 debrief.

## Evidence
- `tests/test_tool_images_types.py:255` — `<= 4115` (the `app.py` line count).
- `tests/test_python_module_size.py` ALLOWANCE — `"interfaces/web/app.py": 4115` (line 33), the single source the 800-line rule reads.

## Corrective Action
*(written at completion)*

Suggested: delete the duplicate assertion (the ALLOWANCE guard already covers it), or have it read the ceiling from ALLOWANCE. Keep whatever else that test checks.

## Verification
`python -m pytest tests/test_tool_images_types.py tests/test_python_module_size.py -x --timeout 120` passes; raising ALLOWANCE for `app.py` alone no longer needs a second edit.

## Sign-Off
*(written at completion)*
**Reviewer**: —
**Verdict**: —
**Commit**: —
