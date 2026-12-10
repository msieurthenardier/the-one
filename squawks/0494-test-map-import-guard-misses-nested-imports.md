# Squawk 0494: the `scripts/test_map` import guard misses imports nested in functions

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-10
**Completed**: —

## Report
From the Mission 40 Flight 3 debrief. The flight-review fix pass deleted a static floor-import
test as redundant. That test also caught a `scripts.test_history` import nested inside a
function in `scripts/test_map/floor.py`. The guard that remains walks module-level statements
only, so a lazy import added to `floor.py` would pass it, though DD12 requires the crash fallback
to import nothing from `scripts.test_history`. The behaviour test with the package unimportable
still catches it, but only at run time. Add a check that walks the whole tree of `floor.py`
(and `testfiles.py`, which it uses) with `ast.walk`, keeping the module-level rule for the
other modules (`__main__.py` imports the cap stage lazily, by design).

## Evidence
- `tests/test_test_map_per_test_resolve.py::test_no_test_map_module_imports_test_history_at_module_level`:
  `for node in ast.parse(...).body:  # top level only`.
- `scripts/test_map/floor.py:6`: "imports nothing from ``scripts.test_history``".

## Corrective Action
*(written at completion)*

## Verification
The new check fails when a nested `from scripts.test_history import common` is added inside a
function in `floor.py` (falsified, then reverted), and passes on the current tree.

## Sign-Off
*(written at completion)*
