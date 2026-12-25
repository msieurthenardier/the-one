# Squawk 0561: The standard gate leaves out new browser tests

**Status**: open
**Type**: defect
**Severity**: grounding
**Reported**: 2026-12-25

## Report
A browser test added to a file that already exists is never picked by `make gate`: not as an edited test and not by doodlebug's ranking. The gate passes without it and does not say that it was left out. All 12 browser tests that sortie 37 added were missed this way.

## Evidence
Read in the code, and counted in this repository's test catalog: 12 collected browser tests have no lane, and they are exactly the 12 that sortie 37 added.
- `scripts/test_history/catalog.py::_record` gives a new test the lane of its previous record, so a new one has none.
- The same file calls `_refresh_lanes` only for a fresh catalog, a change to `run-tests.sh`, or a change in the set of test files. A new test in an existing file is none of these.
- `scripts/gate/stage.py` — `if rec.get("lane") and items:` drops the record without a message.

Until it is fixed, run each new browser test by name through `scripts/run-tests.sh`.

## Corrective Action

## Verification
A test that adds a function to an existing browser test file, syncs the catalog, and expects the gate's edited step to pick it. It must fail without the fix. A record that still has no lane is named in the gate's output.
