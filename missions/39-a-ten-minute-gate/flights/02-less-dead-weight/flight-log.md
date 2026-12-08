# Flight Log: Less Dead Weight

**Flight**: [Less Dead Weight](flight.md)

## Summary

*(written as the flight progresses)*

## Leg Progress

*(one entry per leg)*

## Decisions

- **2026-12-08, the operator (ATC relayed the same answers):** per-test usage plus assertion
  review; a mid-flight checkpoint for the uncovered-deletion list; Python unit/API tier only
  for tier moves; time saved measured, with no fixed bar.

## Flight Director Notes

- **2026-12-08: planning.**
  - Branch `flight/02-less-dead-weight` from `main` at `45270558`, Flight 1's merge.
  - The selector's map rebuild (`make test-map`) was started in the background at load 0.12,
    as Flight 1 debrief Recommendation 1 requires before any measurement.
  - Flight 1's closing gate-full per-test junit is copied to the scratchpad as the baseline
    (`baseline-f1-gatefull/`, 26 files).
- **Survey of that junit:**
  - flow files: 2,109 tests, 5,798 s summed (74%);
  - `test_ui_*`: 2,756 tests, 1,037 s;
  - other: 603 tests, 1,046 s.
- **Design review (Architect, Opus), cycle 1: approve with changes.** All fixes applied:
  - High:
    - parametrized and engine variants would flood the shortlist: WebKit records no JS, and
      siblings contain each other. DD2 now treats a parametrized test as one unit, excludes
      engine variants, and covers an engine-parametrized test only by a same-engine test;
    - DD1 lacked a mechanism for module-scoped spawns. Added a `pytest_fixture_setup` scope
      hook, a `shared-server` mark, and per-test `fixturenames`. Citation row 5 was wrong
      (`conftest.py:380/394` are the Playwright fixtures) and is corrected.
  - Medium:
    - per-test JS is now taken at each test boundary, to split module-scoped pages;
    - DD6 re-pointing needs `now: null` plus `into`; added an intra-file removal check;
    - DD7 replay (b) uses junit-derived durations on both sides, and reports net savings;
    - DD4 notes the bare router and its limits;
    - the baseline per-test times are made durable in the git common dir;
    - every per-leg gate is FULL (harness edits), and this is budgeted.
  - Low:
    - a re-check of the map commit at Leg 1;
    - a flake-tolerant per-test build;
    - DD8 and DD9 wording.
  - Suggestions taken: per-line Python comparison, greedy set cover, a cross-lane union, a
    split trigger for Leg 2, and the new make target in CLAUDE.md.
  - No second cycle: the fixes refine mechanisms inside an unchanged flight shape. The flight
    is `ready`.
