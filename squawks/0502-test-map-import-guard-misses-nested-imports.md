# Squawk 0502: the `scripts/test_map` import guard misses imports nested in functions

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-10
**Completed**: 2026-12-10

*Renumbered from 0494 at completion. Sortie 26's debrief logged its own squawks 0493-0500 at
the same time; Mission 40 Flight 3's debrief cites this squawk as 0494.*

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
Added `test_crash_fallback_modules_import_nothing_from_test_history_anywhere` beside the existing
guard in `tests/test_test_map_per_test_resolve.py`. It walks the whole AST (`ast.walk`) of
`scripts/test_map/floor.py` and `testfiles.py` and fails on any `Import` or `ImportFrom` (absolute
or relative, including `from scripts import test_history`) that names `test_history`. The
module-level test is unchanged and still covers the other modules.

## Verification
- The new check fails when a nested `from scripts.test_history import common` is added inside a
  function in `floor.py` (falsified: `AssertionError: assert ['floor.py: s...story.common'] == []`),
  and passes on the current tree after the edit was removed (`git diff -- scripts/test_map/floor.py`
  empty).
- `tests/test_test_map_per_test_resolve.py`: 19 passed. `ruff check` and `ruff format --check` clean.
- Gate (batch with squawk 0501), query: `Two squawks: a new AST-walk test in
  tests/test_test_map_per_test_resolve.py guarding scripts/test_map floor.py and testfiles.py
  against any scripts.test_history import, and a flight-debrief crew Markdown edit; could break the
  test-map unit tests`. Result: `13831 passed, 16 skipped`; `standard gate: capped: 0 item(s) of at
  most 100`; `standard gate: no browser tests selected`; no FULL line.

## Sign-Off
Reviewer (Haiku; no security-sensitive surface), 2026-12-10: `[HANDOFF:confirmed]`, no
blocking issues. It checked absolute, `from scripts import test_history` and relative forms,
no false positive on an unrelated name, the module-level test unchanged; 19 passed, ruff clean.
The falsification is the Developer's (not re-run by the Reviewer, which edits nothing).
Committed in the `squawk: turnaround 2026-12-10` commit on `squawk/turnaround-2026-12-10`.
