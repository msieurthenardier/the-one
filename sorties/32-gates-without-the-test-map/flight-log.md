# Flight Log: Gates without the test map

**Flight**: [Gates without the test map](flight.md)

## Summary
Charter agreed 2026-12-21 (operator: "yes, create sortie 32"). Status `planning`; flight design next.

### Flight Director Notes
- **Origin, 2026-12-21.** After the v1.6.0 tag the operator approved the map rebuilds, then said "lets stop using the test map" while they ran. `make test-map` had already finished (exit 0, 26 lanes, Chromium only, map written at `318d4825`); `make test-map-per-test` was stopped after about 52 minutes by its Developer's own task id, and its store was not rewritten. It left `.git/the-one-test-map/raw-pertest-20261221-162235-o13dcbzu`, which is left on disk (charter constraint).
- **Scope chosen by the operator:** "Sortie: doodlebug picks", over "stop rebuilding only" and "remove it entirely".
- **Qualified as a sortie:** one outcome (the gate picks without a map, nothing to rebuild); one cluster of decisions (how the gate picks, what is kept and what goes); one flight (about two legs); no new subsystem (mostly removal). No active mission covers it.
- **Overlap check:** sortie 25 ("The hundred that matter") still reads `ready`, but its work was carried into Mission 40; its stale status is bookkeeping, not a dependency of this sortie. Sortie 12 (`planning`) is unrelated.
- **Worktree.** Planned in its own worktree, `/home/cprch/projects/the-one-sortie-32`, on branch `sortie/32-gates-without-the-test-map` from `main` at `318d4825`, because another session is working squawk 0535 in the main checkout.
- **What the first read showed** (Flight Director, before design): `scripts/test_map` (about 4,580 lines) mixes the map (record, build, store, per-test, usage, most of select) with helpers the gate still needs (`testfiles` and `floor`, `shell_lanes`, `diff`, `rules`, `spawners`, `baseline.node_id`). `scripts/test_history` modules that read the map: `freshness`, `code_match`, `survey`, `replay`, `classify`, `common`, `record`. The floor runs only the area entries a change "reaches" (a breadth from per-test data); without the map it runs every area entry, and its size against the 100 is measured at design.

- **Code survey (read-only agent, 2026-12-21).** Without a map today's gate goes FULL `map`: every floor entry, no edited picks, a score fill. `reached` comes only from the per-test store. doodlebug ranks files (one passage, one function each). `record.py` and `classify.py` import map modules at module level and `history_py` swallows errors, so a careless deletion would stop failure recording silently. Floor: 27 items under Chromium, 38 under both engines.
- **Operator design answers, 2026-12-21:** the floor runs "Only on app changes"; with no query or no doodlebug, "Nothing more"; test history "Record only". The tuning tools go with the map (stated; no objection).
- **Design review, cycle 1 (Architect, Opus): approve with changes.** Two high issues: the ranked step had no trigger (a docs-only squawk with a query would have run 100 browser tests); leg 1's in-place rewrite would break the still-present survey and replay and leave star-import shims that monkeypatches miss. Medium: the gate code left in `test_history`; DD2's path classes, final `HARNESS` and the can't-compute case; a resolution's `class`; incomplete `report` and test-history cut lists; the recording test missing the resolution and catalog paths; `gate-release` at leg 2 against the pre-release-only rule. Several low ones (recorder call sites, the engines pass's home, the capped-file and JSON keys, `left out:`, flags, the dead `--select` path, README.md:227, a per-leg doodlebug re-check).
- **Operator answer after cycle 1:** the ranked step runs only for a "Browser-relevant only" change with a query (DD3).
- **Flight Director calls folded in after cycle 1:** leg 1 additive in a new `scripts/gate/`, leg 2 moves without shims and deletes; the whole gate (cap stage, picker) moves to `scripts/gate/` and `scripts/test_history/**` leaves `HARNESS`; map-free path picks dropped as a recorded trade-off (DD4); the can't-compute case fails safe (floor, both engines, ranked); new resolutions write `class` `"authoring"` or `"unknown"`; `report` keeps runs, open, fullruns, failures and last failure and drops score, catch, flake, fix, churn and the deletion candidates (decided now rather than by the adaptation clause); two recording tests; `make test-browser` (Chromium, every lane) instead of `make gate-release`; `make test-map` and `make test-map-per-test` left as stubs that exit 2. Spec rewritten; cycle 2 started.
- **Design review, cycle 2 (Architect, Opus): approve with changes, no high issues.** Cycle 1's issues were resolved except four only partly done. All of cycle 2's points were folded in by the Flight Director without a third cycle (the limit is two; no point needed an operator decision):
  - `report`'s failures column counts a function's episodes, not `changes`, which reads 0 for new records.
  - Python prints the gate's selection lines and the shell reads only `count`, `engines` and `error`.
  - Leg 1 widens `record._CANDIDATE_KEYS`, which would otherwise drop the new keys.
  - **Reversal of a cycle-1 call:** `scripts/test_history/**` stays in `HARNESS`, because the gate imports `catalog` and the durations reader and the recorder runs on every browser run. `OFFLINE_TOOLS` stays as its exclude, and `tests/browser/_floor.py` joins `HARNESS`. Leg 1 uses an interim list.
  - Leg 1 writes the rule as new code that imports no `cap*` module: importing `cap_quota` loads 17 `scripts.test_map` modules (the reviewer measured this). Leg 2 deletes every `cap*.py` and moves only `picker` and the helpers.
  - Leg 1's guard uses fully qualified direct imports. Leg 2 replaces it with a subprocess `sys.modules` check.
  - The floor's isolation guards (package top level and `floor`/`testfiles`) move and widen; `__main__` imports the rule lazily.
  - The worktree's own `.venv` is a prerequisite; the main checkout's venv is never synced.
  - Smaller items: the `report` kept list; the missed recorder call site (`test_browser_app_pool.py:352`); the crew-doc items; DD5's exact `ranked:` lines; `TEST_TIMEOUT=3600` and the run records; recording-test setup (unset `THE_ONE_TEST_HISTORY=0`, commit the function first).
  - Suggestions taken: no collect for a change that isn't browser-relevant; `_harness_sizes` covers `scripts/gate/` from leg 1; DD4 notes the loss of `script-refs`.
- **doodlebug serves the worktree** (Flight Director, read-only `dbug status`): 0.5.0, 267 tests, all with keyword entries and vectors.
- **Re-check of the sortie gate after design:** one cluster of decisions, two legs (leg 2 in two named passes), no second cluster surfaced. It stays a sortie.

## Leg Progress

---

## Decisions

---

## Deviations

---

## Anomalies
