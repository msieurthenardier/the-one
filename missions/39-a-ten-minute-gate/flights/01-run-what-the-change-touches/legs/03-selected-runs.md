# Leg: selected-runs

**Status**: completed
**Flight**: [Run What the Change Touches](../flight.md)

## Objective

Run a selection. This leg delivers:
- a `--select FILE` mode for `scripts/run-tests.sh` (selected files per lane, plus a
  `selected-smoke` child);
- the per-lane WebKit setting;
- the `smoke` marker on one or two tests per canonical lane, with a guard;
- a preview `make gate-changed` target;
- one real selected run.

`make gate` is not changed; that waits for the operator's approval after the backtest (Leg 4).

## Context

- **Leg 2's landed format.** A selection with no entries is comments only (`#` lines carrying
  the base, the map commit and the warnings), and must be read as "run nothing". `--json`
  also carries `smoke_reasons` and `base`.
- Split from the original `change-selector` leg at design review (2026-12-07). This leg
  consumes Leg 2's selection file format (Leg 2, criterion 6):
  - one entry per line: a repo-relative test file path, a node id (`path::name`, no
    parametrize brackets), or a single `FULL <reason>` line;
  - `#` comments allowed.
- Flight design decisions this leg implements: DD3 (lane scheduling of selected files), DD5
  (smoke marker, pseudo-lane and guard), DD8 (per-lane WebKit).
- **DD8 decision (Flight Director, 2026-12-07).** WebKit is *required* for the contracts lanes
  and `layout` in every `--parallel` run.
  - CLAUDE.md already says to run them with `THE_ONE_REQUIRE_WEBKIT=1`; the runner now sets it
    instead of relying on the caller.
  - A caller who exports any value (CI exports `1`) keeps it.
  - On a host without WebKit, those lanes now fail instead of skipping. That is the intended
    strictness. This host has WebKit set up (`scripts/setup-webkit-userland.sh`).

## Inputs

- `scripts/run-tests.sh`:
  - `set -euo pipefail` (:19);
  - argument loop (:127-147) and the `--parallel`/`--lane` exclusivity check (:149);
  - `LANE_LIST` and `CANON_LANES`, the `BUDGET` table, the comment at :296-298;
  - `resolve_lane` (:327), `schedule_lanes` (:378), parallel mode (:388+);
  - `launch_lane` (:494-506), which re-invokes `bash "$0" --lane "$l" -p no:cacheprovider …`;
  - the summary and over-budget code that reads `${BUDGET[$l]}`.
- `tests/test_run_tests_lanes.py`:
  - argument errors (:338);
  - `--plan` row regex (:352);
  - help names every lane (:390);
  - a test that bans `--lane`/`--parallel` in pytest args (:441);
  - a CI-script grep (:503).
- `tests/browser/_ui_engines.py:73-77` `webkit_policy`: with `THE_ONE_REQUIRE_WEBKIT=1` a
  failed launch fails the test.
- `pyproject.toml`: markers (:232-235), with the CLI `-m` overriding the `addopts` `-m` (:229).
- `Makefile`: `test-unit` (:229), `test-browser` (:241), `gate` (:244).
- CLAUDE.md "Per-area browser test lanes": "Run the contracts lanes and `layout` with
  `THE_ONE_REQUIRE_WEBKIT=1` (the caller sets it; `run-tests.sh` does not)."
- Leg 2's selector: `python -m scripts.test_map select [--range A..B] --output FILE --explain`.

## Outputs

- `scripts/run-tests.sh`:
  - `--select FILE`;
  - the child selection hand-off through the env var `RUN_TESTS_SELECT_FILE`;
  - the `selected-smoke` child;
  - per-lane WebKit;
  - help text, and the comment at :296-298 updated.
- `tests/test_run_tests_lanes.py`: new cases.
- `pyproject.toml`: the `smoke` marker. `@pytest.mark.smoke` on one or two tests in each of the
  26 canonical lanes.
- A unit-tier smoke-set guard: `tests/test_smoke_set.py` or similar.
- `Makefile`: `gate-changed`.
- CLAUDE.md: the WebKit sentence (the runner sets it for those lanes; a caller's export wins)
  and one line for `make gate-changed` under Commands, marked preview. Leg 5 rewrites the gate
  tiers.
- `the_one/agents.md`: the "Parallel test runner contract" section gains `--select`,
  `selected-smoke` and per-lane WebKit.
- Flight log: the `--plan --select` output and the real run's numbers.

## Acceptance Criteria

1. **`--select FILE` argument rules.**
   - `--select` needs `--parallel N`. With `--lane`, or without `--parallel`, it exits 2 with a
     message, as the other argument errors do.
   - A missing or unreadable file also exits 2.
   - Both are added to `test_parallel_argument_errors_exit_2`, or a sibling test.
2. **Child hand-off.**
   - The parent exports `RUN_TESTS_SELECT_FILE=<abs path>` to each lane child. The child's argv
     stays `--lane <lane> …`, so the `--parallel`/`--lane` rule and the :441 test are
     untouched.
   - In `--lane` mode with `RUN_TESTS_SELECT_FILE` set, the child intersects `lane_files`
     (after `resolve_lane`) with the file's whole-file entries.
   - A direct user `--lane X` run never sees the var unless they export it.
3. **Scheduling.**
   - A `FULL …` selection runs exactly the normal full parallel mode.
   - Otherwise only canonical lanes with at least one selected whole file are started, longest
     budget first.
   - All node-id entries run in one `selected-smoke` child, launched last, as
     `-m browser <node ids…> -p no:cacheprovider` plus the pytest args, with its own junit and
     log files.
   - An empty selection prints "no browser tests selected" and exits 0.
   - `--plan --select` prints the selected schedule with per-lane file counts and the smoke
     node count.
4. **`selected-smoke` is safe under `set -u`.** Code paths that read `BUDGET[...]`, the
   summary and the over-budget check treat it explicitly (no budget, no over-budget warning).
   It is not added to `CANON_LANES`, `LANE_LIST` or the partition, and `--lane selected-smoke`
   is not a user-facing lane. Budget-overrun warnings are skipped for every lane in selection
   mode, because the lanes are partial.
5. **Per-lane WebKit (DD8).**
   - In every `--parallel` run, with or without `--select`, children for `contracts-*` and
     `layout` start with `THE_ONE_REQUIRE_WEBKIT=1` unless the variable is already set in the
     caller's environment (`[[ -z ${THE_ONE_REQUIRE_WEBKIT+x} ]]`).
   - The `selected-smoke` child gets it when any node id is in a contracts or `layout` file.
   - `--plan` prints `webkit=required` per lane where it applies.
   - A `tests/test_run_tests_lanes.py` test checks this through `--plan` output, without
     running browsers.
6. **Smoke tags and guard (DD5).**
   - `smoke` is registered in `pyproject.toml` markers.
   - One or two tests in each of the 26 canonical lanes carry `@pytest.mark.smoke`. Choose
     tests that load the lane's main surface and are short; the map's per-file durations help
     (`python -m scripts.test_map show` or the store API).
   - The guard asserts every canonical lane has at least one smoke test and that the total is
     at most 60. It gets lane files from `scripts/run-tests.sh --lane <lane> --list` and
     markers from an `ast` scan, never by running pytest.
   - The tagged tests pass. Run them as a `--select` file of their node ids, which also
     exercises criterion 3.
7. **`make gate-changed`.**
   - It runs `test-unit`, then
     `python -m scripts.test_map select --output <tmp> --explain`, then
     `bash scripts/run-tests.sh --parallel 3 --select <tmp>`.
   - It passes the caller's `THE_ONE_TEST_NETNS` and `TEST_TIMEOUT` through, as `test-browser`
     does.
   - Its `##` help line marks it as the standard gate's preview. `make gate` is unchanged.
8. **One real selected run.**
   - From the main tree, take one of Leg 2's hand-made ranges: (a), (b) or (c) from Leg 2's
     criterion 9.
   - Run `python -m scripts.test_map select --range … --output <file>`, then
     `THE_ONE_TEST_NETNS=1 bash scripts/run-tests.sh --parallel 3 --select <file>`.
   - The tests run against the main tree's code. That is fine, because this checks the runner,
     not the change.
   - Record wall time, load at start, the lanes started, and the file and node counts. Confirm
     from the lane logs and junit that only the selected files and smoke nodes ran.
9. **Docs.** CLAUDE.md (the WebKit sentence and the `gate-changed` preview line) and the
   agents.md runner contract, as listed in Outputs.
10. **No regressions.**
    - `THE_ONE_TEST_NETNS=1 make test-unit` passes, including `tests/test_run_tests_lanes.py`
      and the guard.
    - `bash scripts/run-tests.sh --parallel 3 --plan` (no `--select`) lists the same 26 lanes in
      the same order as before, plus the WebKit column.
    - `bash -n scripts/run-tests.sh` passes.
    - ruff check and format are clean.

## Verification Steps

- Criteria 1 to 5: `tests/test_run_tests_lanes.py` additions (they use the existing
  `FAKE_PYTHON` pattern where they need a run). `--plan --select` output in the flight log.
- Criterion 6: the guard test, plus the smoke-only selected run (lane logs).
- Criteria 7 and 8: `make help`; the real run's numbers in the flight log.
- Criteria 9 and 10: diffs and command outputs reported.

## Implementation Guidance

1. **`run-tests.sh` first.**
   - Parse `--select` beside `--plan` and validate it after the loop.
   - In parallel mode, read the file once:
     - a `FULL` first line falls through to the normal path;
     - otherwise split it into whole files and node ids;
     - filter `sched` by computing each lane's intersection with `resolve_lane`.
   - Export `RUN_TESTS_SELECT_FILE` in `launch_lane` (the env on that one command) and add the
     `selected-smoke` launch.
   - Add the WebKit env per lane in `launch_lane`.
   - Keep the parent's cleanup and watchdog paths unchanged.
2. **Tests for the runner** next, using the existing fake-python harness in
   `tests/test_run_tests_lanes.py`.
3. **Smoke tags** with the edit tool. For a contracts file parametrized over engines, tag one
   test; both engine params run, which is correct. Then the guard, then the smoke-only
   selected run.
4. **The Makefile target**, then the real run (criterion 8). Check the host first (`uptime`,
   `ps`). Run it in the background and wait for the completion notification.
5. **Docs last.**

## Edge Cases

- **A selection naming a test file that no canonical lane owns** (e.g. the pixel-only snapshot
  file): it cannot happen through the selector, which emits only browser test files. If it
  does, `run-tests.sh` warns and ignores the entry.
- **A selected file in a lane whose other files are not selected:** that lane starts for it
  alone.
- **A node id whose file is also selected in full:** the selector already de-duplicates. The
  runner does not need to.
- **`TEST_LANE_DIR` reuse:** `selected-smoke.xml` and `.log` are cleared like the lane files.
- **Interrupting a selected run:** the parent's existing cleanup covers the `selected-smoke`
  child, because it goes through `launch_lane` bookkeeping.

## Citation Audit

Checked at Leg 3 design (2026-12-07):
- `run-tests.sh`: `set -euo pipefail` :19, argument loop :127-147, exclusivity :149,
  `resolve_lane` :327, `schedule_lanes` :378, `launch_lane` :494-506, WebKit comment :296-298;
- `tests/test_run_tests_lanes.py`: :338, :352, :390, :441, :503 (per the Leg 2 design review);
- `_ui_engines.py:73-77`;
- `pyproject.toml` :229, :232-235;
- `Makefile` :229, :241, :244;
- the CLAUDE.md WebKit sentence (line 143).
